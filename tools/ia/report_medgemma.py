#!/usr/bin/env python3
"""Informe por paciente con MedGemma 4B-it local (texto + cortes 2D).

No envía datos de salud a APIs externas. La salida en claro se escribe fuera
del repo (por omisión /workspace/_private_ar_medico/ia_informe/). El informe
nace como propuesta (review.status=propuesta, source=interpretacion_ia) y
«no es un diagnóstico».

El modelo oficial google/medgemma-4b-it está sujeto a los términos HAI-DEF
(https://developers.google.com/health-ai-developer-foundations/terms).
El binario GGUF local es una cuantización comunitaria (p. ej. mradermacher)
con la misma licencia; no se versiona.

Uso:
  MEDGEMMA_MODEL=/ruta/medgemma-4b-it.Q4_K_M.gguf \\
  MEDGEMMA_MMPROJ=/ruta/medgemma-4b-it.mmproj-f16.gguf \\
  python3 tools/ia/report_medgemma.py --case /ruta/case.json --out /ruta/informe.json \\
      --image corte1.png --image corte2.png

El modelo no lee el volumen 3D: solo los cortes 2D que se le pasan.
"""
from __future__ import annotations

import argparse, json, os, subprocess, sys, time, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIN = os.environ.get(
    'LLAMA_MTMD',
    '/workspace/_private_models/llama-bin/llama-b12320/llama-mtmd-cli',
)
DEFAULT_MODEL = os.environ.get(
    'MEDGEMMA_MODEL',
    '/workspace/_private_models/medgemma/medgemma-4b-it.Q4_K_M.gguf',
)
DEFAULT_MMPROJ = os.environ.get(
    'MEDGEMMA_MMPROJ',
    '/workspace/_private_models/medgemma/medgemma-4b-it.mmproj-f16.gguf',
)
DEFAULT_OUTDIR = Path(os.environ.get('MEDGEMMA_OUT', '/workspace/_private_ar_medico/ia_informe'))
MODEL_NAME = 'MedGemma-4B-it'
MODEL_VERSION = 'Q4_K_M+mmproj-f16 (llama.cpp b12320, CPU)'
LICENSE = 'Health AI Developer Foundations (HAI-DEF)'
LICENSE_URL = 'https://developers.google.com/health-ai-developer-foundations/terms'

SYSTEM = (
    'Eres un modelo de lenguaje médico que redacta un INFORME PRELIMINAR de apoyo para el médico tratante. '
    'No eres un dispositivo médico y no emites un diagnóstico. El médico debe confirmar, modificar o descartar cada propuesta. '
    'Usa ÚNICAMENTE los laboratorios y mediciones que aparecen en el texto del usuario, y lo que se ve en los cortes 2D adjuntos. '
    'NO inventes cifras (UH, milímetros, volúmenes, fechas, valores de laboratorio, número de litos, ni hallazgos en órganos no mostrados). '
    'Si un dato no está en la tabla ni se ve con claridad en las imágenes, escribe «no evaluable en estos cortes / no medido». '
    'No tienes el volumen 3D completo: solo los cortes axiales adjuntos. No afirmes haber revisado toda la TC. '
    'Redacta en español, claro y breve. Marca el informe como «Propuesta de IA, no es un diagnóstico».'
)


def available():
    return Path(DEFAULT_BIN).is_file() and Path(DEFAULT_MODEL).is_file() and Path(DEFAULT_MMPROJ).is_file()


def _labs_from_case(case: dict) -> list[dict]:
    rows = []
    clin = case.get('clinical') or {}
    for d in clin.get('documents') or []:
        if d.get('type') != 'laboratorio' and not (d.get('id') or '').startswith('lab-'):
            continue
        for k in d.get('key_values') or []:
            rows.append({
                'document': d.get('title') or d.get('id'),
                'name': k.get('name'), 'value': k.get('value'), 'unit': k.get('unit') or '',
                'flag': k.get('flag'), 'flag_text': k.get('flag_text'),
            })
    for item in clin.get('laboratorios') or []:
        rows.append({
            'document': 'clinical.laboratorios',
            'name': item.get('name') or item.get('analito'),
            'value': item.get('value') or item.get('valor'),
            'unit': item.get('unit') or item.get('unidad') or '',
            'flag': item.get('flag'),
        })
    return rows


def _findings_brief(case: dict) -> list[dict]:
    out = []
    for f in case.get('findings') or []:
        out.append({
            'id': f.get('id'), 'title': f.get('title'), 'organ': f.get('organ'),
            'location': f.get('location'), 'size_mm': f.get('size_mm'),
            'hu_max': f.get('hu_max') if 'hu_max' in f else f.get('hu'),
            'review': (f.get('review') or {}).get('status'),
        })
    return out


def build_user_prompt(case: dict, image_notes: list[str] | None = None) -> str:
    c = case.get('case') or {}
    lines = [
        'Elabora un informe preliminar estructurado (propuesta de IA, no es un diagnóstico) con: '
        '1) Resumen  2) Hallazgos relevantes  3) Laboratorios fuera de rango o relevantes  '
        '4) Sugerencias para el médico (no son prescripción ni diagnóstico)  5) Urgencias o prioridades  '
        '6) Limitaciones (incluye que solo viste los cortes 2D adjuntos, no el volumen 3D).',
        '',
        f"Estudio: {c.get('study') or 'TC'} . Fecha: {c.get('date') or 'no indicada'}. "
        f"Título: {c.get('title') or ''}.",
        '',
        'Laboratorios YA MEDIDOS (no inventes otros):',
    ]
    labs = _labs_from_case(case)
    if not labs:
        lines.append('(no se pasaron laboratorios estructurados en este JSON)')
    for r in labs:
        flag = f" ({r['flag']})" if r.get('flag') else ''
        unit = f" {r['unit']}" if r.get('unit') else ''
        lines.append(f"- {r['name']}: {r['value']}{unit}{flag}")
    lines += ['', 'Hallazgos/mediciones YA REGISTRADOS en el caso (úsalos; no inventes otras cifras):']
    briefs = _findings_brief(case)
    if not briefs:
        lines.append('(no hay hallazgos en este JSON)')
    for f in briefs:
        bits = [f.get('id'), f.get('title'), f.get('location')]
        if f.get('size_mm') is not None:
            bits.append(f"tamaño {f['size_mm']} mm")
        if f.get('hu_max') is not None:
            bits.append(f"{f['hu_max']} UH")
        lines.append('- ' + ' · '.join(str(b) for b in bits if b))
    if image_notes:
        lines += ['', 'Cortes 2D adjuntos (no es el volumen 3D completo):']
        lines += [f'- {n}' for n in image_notes]
    return '\n'.join(lines)


def run_medgemma(prompt: str, images: list[str], *, n_predict=800, threads=8, ctx=8192, temp=0.2, system=SYSTEM):
    if not available():
        return {'ok': False, 'error': 'MedGemma o llama-mtmd-cli no están instalados en esta máquina.'}
    for p in images:
        if not Path(p).is_file():
            return {'ok': False, 'error': f'No está la imagen {p}'}
    binp = Path(DEFAULT_BIN)
    env = os.environ.copy()
    env['LD_LIBRARY_PATH'] = str(binp.parent) + (':' + env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as fh:
        fh.write(prompt)
        prompt_path = fh.name
    cmd = [
        str(binp), '-m', DEFAULT_MODEL, '--mmproj', DEFAULT_MMPROJ,
        '-sys', system, '-f', prompt_path,
        '-n', str(n_predict), '-c', str(ctx), '-t', str(threads),
        '-ngl', '0', '--no-mmproj-offload', '--temp', str(temp), '--perf',
    ]
    if images:
        cmd += ['--image', ','.join(str(Path(p).resolve()) for p in images)]
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    finally:
        os.unlink(prompt_path)
    elapsed = time.time() - t0
    stderr, stdout = proc.stderr or '', proc.stdout or ''
    timings = _parse_timings(stderr)
    timings['elapsed_s'] = round(elapsed, 2)
    timings['exit'] = proc.returncode
    if proc.returncode != 0:
        return {'ok': False, 'error': stderr[-2000:], 'timings': timings, 'raw': stdout}
    text = _extract_text(stdout)
    return {'ok': True, 'text': text, 'raw': stdout, 'log': stderr, 'timings': timings,
            'model': MODEL_NAME, 'model_version': MODEL_VERSION, 'license': LICENSE}


def _parse_timings(stderr: str) -> dict:
    info = {}
    for line in stderr.splitlines():
        low = line.lower()
        if 'load time' in low or 'loading model' in low:
            info.setdefault('load_lines', []).append(line.strip()[-200:])
        if 'tokens per second' in low or 'tok/s' in low or 'tokens/s' in low:
            info.setdefault('speed_lines', []).append(line.strip()[-240:])
        if 'encoding mtmd' in low or 'mtmd batch encoding done' in low:
            info.setdefault('image_lines', []).append(line.strip()[-240:])
        if 'prompt eval' in low or 'eval time' in low or 'eval     time' in low:
            info.setdefault('eval_lines', []).append(line.strip()[-240:])
    return info


def _extract_text(stdout: str) -> str:
    t = stdout.strip()
    # llama-mtmd-cli usually prints the generation after the prompt; drop obvious banners
    for sep in ('<start_of_turn>model', 'model\n', 'assistant\n'):
        if sep in t:
            t = t.split(sep, 1)[-1]
    t = t.replace('<end_of_turn>', '').strip()
    return t


def to_case_document(text: str, *, doc_id='informe-medgemma', title='Informe IA (propuesta)',
                      images=None, timings=None, qa=None, date=None):
    """Ficha clínica lista para clinical.documents (viaja en c.bin, no al ejemplo)."""
    try:
        from .schema import empty_review, now_mexico, SOURCE_IA
    except ImportError:
        from schema import empty_review, now_mexico, SOURCE_IA
    fecha = date or now_mexico()[:10]
    md = (
        '# Informe IA (propuesta)\n\n'
        '> Propuesta de IA. No es un diagnóstico ni un reporte oficial de radiología. '
        'El médico tratante debe confirmar, modificar o descartar este informe.\n\n'
        f'**Modelo:** {MODEL_NAME} {MODEL_VERSION}\n'
        f'**Licencia:** {LICENSE} — {LICENSE_URL}\n'
        '**Entrada:** laboratorios estructurados + cortes 2D (el modelo no lee el volumen 3D completo).\n\n'
        + (text or '').strip() + '\n'
    )
    if qa and qa.get('notes'):
        md += '\n## Notas de verificación (no inventar datos)\n\n'
        for n in qa['notes']:
            md += f'- {n}\n'
    doc = {
        'id': doc_id,
        'type': 'impresion',
        'title': title,
        'date': fecha,
        'date_text': fecha,
        'source': SOURCE_IA,
        'status': {'level': 'warn', 'text': 'Propuesta de IA · no es un diagnóstico · pendiente de revisión médica'},
        'summary': 'Informe preliminar generado localmente (MedGemma 4B-it). No es un diagnóstico.',
        'verify': 'Toda cifra debe coincidir con laboratorios o mediciones ya registradas; el modelo solo vio cortes 2D, no el volumen 3D.',
        'filename': 'informe-ia-medgemma.md',
        'markdown': md,
        'key_values': [
            {'name': 'Modelo', 'value': f'{MODEL_NAME} {MODEL_VERSION}', 'flag': 'info'},
            {'name': 'Estado', 'value': 'propuesta', 'flag': 'warn', 'flag_text': 'No es un diagnóstico'},
            {'name': 'Entrada', 'value': 'Laboratorios + cortes 2D', 'flag': 'info'},
        ],
        'review': empty_review('propuesta'),
        'model': {'name': MODEL_NAME, 'version': MODEL_VERSION, 'license': LICENSE, 'license_url': LICENSE_URL},
        'audit': [{'fecha': now_mexico(), 'actor': MODEL_NAME, 'de': None, 'a': 'propuesta',
                   'nota': 'Alta automática local. Preliminar hasta revisión humana.'}],
    }
    if images:
        doc['images'] = images
    if timings:
        doc['timings'] = timings
    if qa:
        doc['qa'] = qa
    return doc


def run(path, ctx=None):
    """Adaptador del registro: path = case JSON; ctx puede traer images[], image_notes[], out."""
    ctx = ctx or {}
    case = json.loads(Path(path).read_text()) if path else ctx.get('case') or {}
    images = list(ctx.get('images') or [])
    prompt = build_user_prompt(case, ctx.get('image_notes'))
    result = run_medgemma(prompt, images, n_predict=int(ctx.get('n_predict') or 800),
                          threads=int(ctx.get('threads') or 8))
    if not result.get('ok'):
        return result
    doc = to_case_document(result['text'], images=ctx.get('document_images'), timings=result.get('timings'), qa=ctx.get('qa'))
    out = {
        'ok': True,
        'adapter': 'medgemma-4b-it-informe',
        'source': 'interpretacion_ia',
        'review': {'status': 'propuesta'},
        'disclaimer': 'Propuesta de IA. No es un diagnóstico.',
        'document': doc,
        'text': result['text'],
        'timings': result.get('timings'),
        'model': MODEL_NAME,
        'model_version': MODEL_VERSION,
    }
    dest = ctx.get('out')
    if dest:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Informe local MedGemma 4B (labs + cortes 2D)')
    ap.add_argument('--case', required=True, help='JSON case@1 de entrada (puede incluir clinical.documents de laboratorio)')
    ap.add_argument('--out', default=str(DEFAULT_OUTDIR / 'informe.json'))
    ap.add_argument('--image', action='append', default=[], help='Corte 2D (repetible)')
    ap.add_argument('--image-note', action='append', default=[], dest='image_notes')
    args = ap.parse_args(argv)
    ctx = {'images': args.image, 'image_notes': args.image_notes, 'out': args.out}
    result = run(args.case, ctx)
    if not result.get('ok'):
        print(result.get('error') or result, file=sys.stderr)
        sys.exit(1)
    print('escrito', args.out)
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)

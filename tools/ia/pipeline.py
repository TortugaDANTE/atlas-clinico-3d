#!/usr/bin/env python3
"""Pipeline local: archivo → detección de modalidad → modelo → hallazgos case@1 (propuesta).

Uso:
  python3 tools/ia/pipeline.py FILE [FILE...] [-o out.json] [--precompute anatomy.json] [--mask mask.npy] [--task kidney]

No envía datos de salud a APIs externas. Cada hallazgo nace con review.status=propuesta.
"""
from __future__ import annotations
import argparse, json, os, sys

# permitir "python3 tools/ia/pipeline.py" desde cualquier cwd
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
# también como paquete relativo si se corre desde tools/
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

def _mods():
    try:
        from tools.ia import detect, registry, schema, labs
    except ImportError:
        from ia import detect, registry, schema, labs  # type: ignore
    return detect, registry, schema, labs


def run_paths(paths, *, precompute=None, mask=None, task=None, out=None, case_id='local'):
    detect, registry, schema, labs = _mods()
    registry.register_builtins()
    all_findings = []
    reports = []
    laboratorios = []
    for path in paths:
        det = detect.detect(path)
        adapters = registry.by_modality(det['modality'])
        # Si es LAB, el motor de rangos tiene prioridad
        if not adapters:
            # probar stubs para documentar
            stubs = [a for a in registry.list_adapters() if det['modality'] in [m.upper() for m in a.get('modalities', [])]]
            reports.append({'path': path, 'detection': det, 'ok': False,
                            'message': 'No hay un modelo ejecutable para esta modalidad en este prototipo.',
                            'stubs': [a['id'] for a in stubs]})
            continue
        ctx = {'detection': det, 'precompute': precompute, 'mask_path': mask, 'task': task, 'findings': all_findings}
        used = None
        result = None
        for a in adapters:
            try:
                result = a['run'](path, ctx)
                used = a['id']
                if result.get('ok') or result.get('findings'):
                    break
            except Exception as e:
                result = {'ok': False, 'message': f'{a["id"]}: {e}', 'findings': []}
                used = a['id']
        findings = (result or {}).get('findings') or []
        if (result or {}).get('laboratorios'):
            laboratorios.extend(result['laboratorios'])
        all_findings.extend(findings)
        reports.append({'path': path, 'detection': det, 'adapter': used, 'ok': bool((result or {}).get('ok')),
                        'message': (result or {}).get('message'), 'n_findings': len(findings),
                        'stub': bool((result or {}).get('stub')), 'scores': (result or {}).get('scores')})
    ev = labs.evaluate_rules(findings=all_findings, laboratorios=laboratorios)
    fragment = schema.case_fragment(
        all_findings, case_id=case_id, alerts=ev['alerts'], actions=ev['actions'], laboratorios=laboratorios or None,
        credits={'ai_models_local': [r.get('adapter') for r in reports if r.get('adapter')]},
    )
    out_obj = {'reports': reports, 'case': fragment, 'rules': ev}
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(out_obj, f, ensure_ascii=False, indent=2)
    return out_obj


def main(argv=None):
    p = argparse.ArgumentParser(description='Pipeline local de IA médica (case@1). Sin APIs externas.')
    p.add_argument('paths', nargs='+', help='Archivos de entrada (DICOM, imagen, CSV/JSON/TXT de labs, NIfTI…)')
    p.add_argument('-o', '--out', help='JSON de salida')
    p.add_argument('--precompute', help='anatomy.json o máscara NIfTI de TotalSegmentator (no corre la red)')
    p.add_argument('--mask', help='Máscara .npy/.nii para el postproceso de UH')
    p.add_argument('--task', help='kidney|aorta|vertebra (postproceso UH)')
    p.add_argument('--case-id', default='local')
    args = p.parse_args(argv)
    result = run_paths(args.paths, precompute=args.precompute, mask=args.mask, task=args.task, out=args.out, case_id=args.case_id)
    # Resumen corto, sin volcar PHI
    print(f"archivos: {len(result['reports'])}  hallazgos: {len(result['case']['findings'])}  "
          f"alertas: {len(result['rules']['alerts'])}  acciones: {len(result['rules']['actions'])}")
    for r in result['reports']:
        print(f"  {os.path.basename(r['path'])}: {r['detection']['modality']}/{r['detection']['kind']} → {r.get('adapter') or '—'} "
              f"({'ok' if r['ok'] else 'no'}{', stub' if r.get('stub') else ''}, {r.get('n_findings', 0)} hallazgos)")
        if r.get('message'):
            print('    ', r['message'])
    if args.out:
        print('escrito', args.out)
    return 0 if all(r['ok'] or r.get('stub') or r.get('n_findings') for r in result['reports']) or result['case']['findings'] else 1


if __name__ == '__main__':
    sys.exit(main())

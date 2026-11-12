"""TotalSegmentator: SOLO precomputo. No ejecuta la red. Lee máscaras o anatomy.json ya generadas."""
from __future__ import annotations
import json, os
from .schema import finding

def available():
    return True  # el adaptador siempre está; run falla claro si no hay precomputo


def run(path, ctx=None):
    ctx = ctx or {}
    pre = ctx.get('precompute') or path
    if not pre or not os.path.exists(pre):
        return {'ok': False, 'stub': False, 'message': 'TotalSegmentator no se ejecuta aquí. Pasa --precompute con anatomy.json o un .nii de máscaras ya generado.', 'findings': []}
    findings = []
    if pre.endswith('.json'):
        from pathlib import Path as _P; data = json.loads(_P(pre).read_text(encoding='utf-8'))
        organs = data.get('organs') or data.get('structures') or []
        # anatomy.json de build_anatomy: lista de definiciones
        n = 0
        for o in organs:
            if isinstance(o, str):
                o = {'id': o, 'label': o}
            n += 1
            label = o.get('label') or o.get('id')
            findings.append(finding(
                id=f'TS{n}', type='segmentacion', title=f'Segmentación automática: {label}',
                organ=o.get('id') or 'cuerpo', location=label,
                note='Segmentación automática (TotalSegmentator), aproximada: sirve para explorar la anatomía, no es una medición ni un diagnóstico. Preliminar hasta revisión humana.',
                confidence_level='media', model='TotalSegmentator', model_version=data.get('segmentation') or 'precompute',
            ))
        return {'ok': True, 'findings': findings, 'message': f'{len(findings)} estructuras leídas del precomputo (no se corrió la red).'}
    # NIfTI de máscaras: solo inventario de etiquetas, sin vol.npy del paciente en la salida
    try:
        import nibabel as nib, numpy as np
        img = nib.load(pre)
        arr = img.dataobj  # no necesariamente cargar todo
        # lectura diferida de valores únicos puede ser cara; muestrear header + unique if small
        data = np.asanyarray(arr)
        labels = [int(x) for x in np.unique(data) if int(x) != 0]
        for i, lab in enumerate(labels, 1):
            vol = int((data == lab).sum())
            findings.append(finding(
                id=f'TS{i}', type='segmentacion', title=f'Etiqueta {lab} (precomputo)',
                organ='cuerpo', location=f'label {lab}',
                note=f'Segmentación automática ya calculada, etiqueta {lab}, {vol} vóxeles. Aproximada; no es un diagnóstico.',
                confidence_level='media', model='TotalSegmentator', model_version='precompute-nii',
            ))
        return {'ok': True, 'findings': findings, 'message': f'{len(labels)} etiquetas en la máscara precomputada.'}
    except ImportError:
        return {'ok': False, 'message': 'nibabel no está instalado; no se pudo leer el NIfTI de máscaras.', 'findings': []}
    except Exception as e:
        return {'ok': False, 'message': f'No se pudo leer el precomputo: {e}', 'findings': []}

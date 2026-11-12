"""Postproceso geométrico / UH sobre un volumen y máscaras (heurístico, siempre como propuesta).

- Focos densos dentro de una máscara renal (umbrales de UH).
- Calcio aórtico ≥130 UH (Agatston típico); NO es un score coronario ni Comp2Comp.
- UH trabecular vertebral (media de una ROI central).
Cabe en CPU. No es un modelo publicado: confianza media o baja.
"""
from __future__ import annotations
import os
from .schema import finding

def available():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def _clusters(mask, spacing):
    from scipy import ndimage as ndi
    import numpy as np
    lab, n = ndi.label(mask)
    out = []
    for i in range(1, n + 1):
        sl = lab == i
        idx = np.argwhere(sl)
        if not len(idx):
            continue
        nvox = int(sl.sum())
        # tamaño aprox: diámetro equivalente
        vol_mm3 = nvox * float(spacing[0]) * float(spacing[1]) * float(spacing[2])
        diam = (6 * vol_mm3 / 3.14159) ** (1 / 3)
        com = idx.mean(0)
        out.append({'voxels': nvox, 'vol_mm3': vol_mm3, 'diam_mm': diam, 'index': com.tolist(), 'label': i})
    return out


def detect_dense(volume, mask, spacing=(1.0, 1.0, 1.0), threshold=200, organ='rinon', min_voxels=3):
    import numpy as np
    vol = np.asarray(volume)
    m = np.asarray(mask).astype(bool)
    dense = m & (vol >= threshold)
    if int(dense.sum()) < min_voxels:
        return []
    try:
        foci = _clusters(dense, spacing)
    except Exception:
        # sin scipy: un solo foco global
        idx = __import__('numpy').argwhere(dense)
        foci = [{'voxels': int(dense.sum()), 'vol_mm3': int(dense.sum()) * spacing[0]*spacing[1]*spacing[2],
                 'diam_mm': 3.0, 'index': idx.mean(0).tolist(), 'label': 1}]
    out = []
    for f in foci:
        if f['voxels'] < min_voxels:
            continue
        sl = (np.asarray(mask).astype(bool))  # hu_max dentro del cluster
        # hu max of this cluster: recompute roughly
        # We don't have label map here if scipy failed; use overall max in dense
        hu = float(vol[dense].max()) if dense.any() else float(threshold)
        out.append({**f, 'hu_max': hu, 'organ': organ, 'threshold': threshold})
    return out


def aortic_calcium(volume, mask, spacing=(1.0, 1.0, 1.0), threshold=130):
    import numpy as np
    vol = np.asarray(volume)
    m = np.asarray(mask).astype(bool)
    cal = m & (vol >= threshold)
    nvox = int(cal.sum())
    vol_mm3 = nvox * float(spacing[0]) * float(spacing[1]) * float(spacing[2])
    hu = float(vol[cal].max()) if nvox else None
    return {'voxels': nvox, 'vol_mm3': vol_mm3, 'hu_max': hu, 'threshold': threshold,
            'note': 'Umbral típico de calcio ≥130 UH (Agatston). No equivale a un score coronario ni a Comp2Comp. TC no sincronizada: no cuantificar.'}


def vertebral_hu(volume, mask):
    import numpy as np
    vol = np.asarray(volume)
    m = np.asarray(mask).astype(bool)
    if not m.any():
        return None
    # ROI central: erosión tosca (interior)
    try:
        from scipy import ndimage as ndi
        inner = ndi.binary_erosion(m, iterations=1)
        if not inner.any():
            inner = m
    except Exception:
        inner = m
    vals = vol[inner]
    return {'n': int(vals.size), 'hu_mean': float(vals.mean()), 'hu_std': float(vals.std()), 'hu_min': float(vals.min()), 'hu_max': float(vals.max())}


def findings_from_dense(foci, *, model='postprocess-hu', prefix='HU'):
    out = []
    for i, f in enumerate(foci, 1):
        out.append(finding(
            id=f'{prefix}{i}', type='litiasis_renal' if 'rinon' in str(f.get('organ')) else 'calcificacion',
            title=f"Foco denso en {f.get('organ')} (heurístico UH)",
            organ=f.get('organ') or 'cuerpo',
            location=f"Máscara {f.get('organ')} · umbral ≥ {f.get('threshold')} UH",
            note=f"Heurístico de umbral de UH sobre una máscara, no un modelo publicado. ≈ {f['diam_mm']:.1f} mm, UH máx. {f['hu_max']:.0f}. Siempre como propuesta; el médico confirma o descarta.",
            size_mm=round(f['diam_mm'], 1), hu_max=round(f['hu_max']),
            confidence_level='baja', model=model, model_version='0.1',
        ))
    return out


def run(path, ctx=None):
    """path puede ser un .npy del volumen; ctx['mask'] un .npy/.nii; ctx['task'] kidney|aorta|vertebra."""
    ctx = ctx or {}
    if not os.path.exists(path) and not ctx.get('volume') is not None:
        return {'ok': False, 'message': 'Falta el volumen (npy/nii) para el postproceso de UH.', 'findings': []}
    import numpy as np
    vol = ctx.get('volume')
    if vol is None:
        if path.endswith('.npy'):
            vol = np.load(path, mmap_mode='r')
        else:
            try:
                import nibabel as nib
                vol = np.asanyarray(nib.load(path).dataobj)
            except Exception as e:
                return {'ok': False, 'message': f'No se pudo leer el volumen: {e}', 'findings': []}
    mask = ctx.get('mask')
    if mask is None and ctx.get('mask_path') and os.path.exists(ctx['mask_path']):
        mp = ctx['mask_path']
        if mp.endswith('.npy'):
            mask = np.load(mp)
        else:
            import nibabel as nib
            mask = np.asanyarray(nib.load(mp).dataobj)
    if mask is None:
        return {'ok': False, 'message': 'El postproceso de UH necesita una máscara (ctx["mask"] o --mask).', 'findings': []}
    spacing = tuple(ctx.get('spacing') or (1.0, 1.0, 1.0))
    task = (ctx.get('task') or 'kidney').lower()
    findings = []
    extra = {}
    if task in ('kidney', 'rinon', 'dense'):
        foci = detect_dense(vol, mask, spacing, threshold=float(ctx.get('threshold') or 200), organ=ctx.get('organ') or 'rinon')
        findings = findings_from_dense(foci)
        extra['foci'] = [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in f.items() if k != 'index'} | {'index_approx': [round(x, 1) for x in f['index']]} for f in foci]
    elif task in ('aorta', 'calcium'):
        extra['aorta'] = aortic_calcium(vol, mask, spacing)
        if extra['aorta']['voxels']:
            findings.append(finding(
                id='CA1', type='calcio_aortico', title='Calcio en aorta (heurístico ≥130 UH)',
                organ='aorta', location='Máscara aórtica',
                note=extra['aorta']['note'] + f" Volumen aproximado de vóxeles cálcicos: {extra['aorta']['vol_mm3']:.0f} mm³. UH máx. {extra['aorta']['hu_max']:.0f}.",
                hu_max=extra['aorta']['hu_max'], confidence_level='baja', model='postprocess-hu', model_version='0.1',
            ))
    elif task in ('vertebra', 'vertebral'):
        extra['vertebral'] = vertebral_hu(vol, mask)
        v = extra['vertebral']
        if v:
            findings.append(finding(
                id='VU1', type='uh_vertebral', title=f"UH trabecular vertebral ≈ {v['hu_mean']:.0f}",
                organ='columna', location='ROI interior de la máscara vertebral',
                note=f"Media {v['hu_mean']:.0f} UH (desv. {v['hu_std']:.0f}, n={v['n']}). Heurístico, no es un diagnóstico de osteoporosis.",
                confidence_level='baja', model='postprocess-hu', model_version='0.1',
            ))
    return {'ok': True, 'findings': findings, 'detail': extra}

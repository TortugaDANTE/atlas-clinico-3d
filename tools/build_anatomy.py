#!/usr/bin/env python3
"""Anatomía completa aproximada del estudio real a partir de una segmentación automática (TotalSegmentator, multilabel .nii)
más umbrales de HU para grasa y la máscara corporal. Salida PRIVADA (nunca versionada) en /workspace/_private_ar_medico/anatomy/:
  anat_<sistema>.glb.gz (mallas en mm, ejes de la app, sin normales), anatomy.json (definiciones de órganos, estadísticas y comprobaciones).
Uso: python3 tools/build_anatomy.py [ruta_segmentacion.nii]   (usa out_full.nii si existe, si no out_fast.nii)
"""
import os, sys, json, gzip, time
import numpy as np, trimesh, nibabel as nib
from scipy import ndimage as ndi
from skimage import measure
from totalsegmentator.map_to_binary import class_map

SRC = '/workspace/tomo'; PRIV = '/workspace/_private_ar_medico'; SEG = f'{PRIV}/seg'; OUT = f'{PRIV}/anatomy'; os.makedirs(OUT, exist_ok=True)
SP = 0.86706640625
segfile = sys.argv[1] if len(sys.argv) > 1 else (f'{SEG}/out_full.nii' if os.path.exists(f'{SEG}/out_full.nii') else f'{SEG}/out_fast.nii')
print('segmentación:', os.path.basename(segfile)); t0 = time.time()
# mismo marco que build_real.py
bones = trimesh.load(f'{SRC}/modelo3d/huesos.stl'); cx = float((bones.bounds[0][0] + bones.bounds[1][0]) / 2); cy = float((bones.bounds[0][1] + bones.bounds[1][1]) / 2); cz = 275.0
v = np.asarray(np.load(f'{SRC}/vol.npy', mmap_mode='r')); Z, R, C = v.shape
CM = class_map['total']; NAME2ID = {n: k for k, n in CM.items()}
seg = np.ascontiguousarray(np.asarray(nib.load(segfile).dataobj).transpose(2, 1, 0)); assert seg.shape == v.shape, (seg.shape, v.shape)
body_f = f'{SEG}/out_body.nii'; body = np.ascontiguousarray(np.asarray(nib.load(body_f).dataobj).transpose(2, 1, 0)) > 0
def M(*names): return np.isin(seg, [NAME2ID[n] for n in names])

# ---- comprobación de orientación/escala contra las máscaras de riñón del estudio (kR / kL) ----
kR = np.load(f'{SRC}/kR.npy', mmap_mode='r'); kL = np.load(f'{SRC}/kL.npy', mmap_mode='r')
def dice(a, b): a = np.asarray(a).astype(bool); return float(2 * (a & b).sum() / max(1, a.sum() + b.sum()))
checks = {'dice_riñon_der_vs_mascara_estudio': round(dice(kR, M('kidney_right')), 3), 'dice_riñon_izq_vs_mascara_estudio': round(dice(kL, M('kidney_left')), 3),
          'cruzado_der': round(dice(kR, M('kidney_left')), 3), 'cruzado_izq': round(dice(kL, M('kidney_right')), 3)}
print('orientación:', checks); assert checks['dice_riñon_der_vs_mascara_estudio'] > 0.7 and checks['dice_riñon_izq_vs_mascara_estudio'] > 0.7, 'orientación incorrecta'

def to_app(vs):  # vs: columnas (z mm, fila mm, col mm) -> app
    return np.column_stack([vs[:, 2] - cx, vs[:, 0] - cz, -vs[:, 1] - cy])
def mesh_mask(mask, ds=1, sigma=0.8, level=0.5, target=None, taubin=6, keep_frac=0.02):
    mask = mask.astype(bool)
    if not mask.any(): return None
    lab, n = ndi.label(mask, structure=np.ones((3, 3, 3)))
    if n > 1:  # quita islas pequeñas (ruido de la segmentación)
        sz = ndi.sum(mask, lab, range(1, n + 1)); keep = np.where(sz >= max(sz.max() * keep_frac, 30))[0] + 1; mask = np.isin(lab, keep)
    idx = np.argwhere(mask); lo = np.maximum(idx.min(0) - 4, 0); hi = np.minimum(idx.max(0) + 5, mask.shape)
    sub = mask[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]].astype(np.float32)
    sub = ndi.gaussian_filter(sub, sigma)
    if ds > 1: sub = sub[::ds, ::ds, ::ds]
    sub = np.pad(sub, 2)
    vs, fs, _, _ = measure.marching_cubes(sub, level, spacing=(1.0 * ds, SP * ds, SP * ds))
    vs = vs - np.array([2.0 * ds, 2 * SP * ds, 2 * SP * ds]) + np.array([lo[0] * 1.0, lo[1] * SP, lo[2] * SP])
    m = trimesh.Trimesh(to_app(vs), fs[:, [0, 2, 1]], process=True)
    if target and len(m.faces) > target: m = m.simplify_quadric_decimation(face_count=int(target))
    if taubin: trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=0.53, iterations=taubin)
    m.fix_normals(); return m

# ---- catálogo: id, etiqueta, sistema, textura, color, estructuras TotalSegmentator, ds, sigma ----
VERT = [f'vertebrae_{n}' for n in ['T8', 'T9', 'T10', 'T11', 'T12', 'L1', 'L2', 'L3', 'L4', 'L5']]
CAT = [
 # digestivo / abdominales
 ('higado', 'Hígado', 'digestivo', 'liver', '#8b3a2e', ['liver'], 2, 1.0), ('bazo', 'Bazo', 'digestivo', 'spleen', '#5a2a3c', ['spleen'], 1, 0.9),
 ('pancreas', 'Páncreas', 'digestivo', 'pancreas', '#d4aa6c', ['pancreas'], 1, 0.8), ('estomago', 'Estómago', 'digestivo', 'stomach', '#c98a82', ['stomach'], 1, 1.0),
 ('esofago', 'Esófago', 'digestivo', 'stomach', '#c98a82', ['esophagus'], 1, 0.7), ('duodeno', 'Duodeno', 'digestivo', 'intestine', '#d9a094', ['duodenum'], 1, 0.8),
 ('intestino_delgado', 'Intestino delgado', 'digestivo', 'intestine', '#dca89c', ['small_bowel'], 2, 1.2), ('colon', 'Colon', 'digestivo', 'colon', '#c48a72', ['colon'], 2, 1.2),
 ('suprarrenal_der', 'Suprarrenal derecha', 'digestivo', 'pancreas', '#d9b25e', ['adrenal_gland_right'], 1, 0.6), ('suprarrenal_izq', 'Suprarrenal izquierda', 'digestivo', 'pancreas', '#d9b25e', ['adrenal_gland_left'], 1, 0.6),
 # urinario
 ('vejiga', 'Vejiga', 'urinario', 'bladder', '#cf8c8a', ['urinary_bladder'], 1, 1.0), ('prostata', 'Próstata', 'urinario', 'bladder', '#c47a78', ['prostate'], 1, 0.7),
 # vascular
 ('aorta', 'Aorta', 'vascular', 'artery', '#b3281f', ['aorta'], 1, 0.8), ('vena_cava_inferior', 'Vena cava inferior', 'vascular', 'vein', '#3a4fa8', ['inferior_vena_cava'], 1, 0.8),
 ('vena_porta', 'Vena porta y esplénica', 'vascular', 'vein', '#3a4fa8', ['portal_vein_and_splenic_vein'], 1, 0.6),
 ('iliaca_art_der', 'Arteria ilíaca derecha', 'vascular', 'artery', '#b3281f', ['iliac_artery_right'], 1, 0.7), ('iliaca_art_izq', 'Arteria ilíaca izquierda', 'vascular', 'artery', '#b3281f', ['iliac_artery_left'], 1, 0.7),
 ('iliaca_ven_der', 'Vena ilíaca derecha', 'vascular', 'vein', '#3a4fa8', ['iliac_vena_right'], 1, 0.7), ('iliaca_ven_izq', 'Vena ilíaca izquierda', 'vascular', 'vein', '#3a4fa8', ['iliac_vena_left'], 1, 0.7),
 # corazón y pulmones (solo lo que entra en el campo del estudio)
 ('corazon', 'Corazón (base)', 'cardiaco', 'artery', '#b84a43', ['heart'], 1, 1.0),
 ('pulmon_der', 'Pulmón derecho (bases)', 'respiratorio', 'spleen', '#c9a0a0', ['lung_upper_lobe_right', 'lung_middle_lobe_right', 'lung_lower_lobe_right'], 2, 1.0),
 ('pulmon_izq', 'Pulmón izquierdo (bases)', 'respiratorio', 'spleen', '#c9a0a0', ['lung_upper_lobe_left', 'lung_lower_lobe_left'], 2, 1.0),
 ('medula_espinal', 'Médula espinal', 'nervioso', 'collecting', '#e6d9a0', ['spinal_cord'], 1, 0.7),
 # óseo individual
 *[(f'vert_{n.split("_")[1]}', f'Vértebra {n.split("_")[1]}', 'oseo', 'bone', '#e6dcc3', [n], 1, 0.7) for n in VERT],
 ('sacro', 'Sacro (S1–S5)', 'oseo', 'bone', '#e6dcc3', ['sacrum', 'vertebrae_S1'], 1, 0.8),
 ('cadera_der', 'Hueso coxal derecho', 'oseo', 'bone', '#e6dcc3', ['hip_right'], 1, 0.8), ('cadera_izq', 'Hueso coxal izquierdo', 'oseo', 'bone', '#e6dcc3', ['hip_left'], 1, 0.8),
 ('femur_der', 'Fémur derecho', 'oseo', 'bone', '#e6dcc3', ['femur_right'], 1, 0.8), ('femur_izq', 'Fémur izquierdo', 'oseo', 'bone', '#e6dcc3', ['femur_left'], 1, 0.8),
 ('costillas_der', 'Costillas derechas', 'oseo', 'bone', '#e6dcc3', [f'rib_right_{i}' for i in range(1, 13)], 1, 0.7), ('costillas_izq', 'Costillas izquierdas', 'oseo', 'bone', '#e6dcc3', [f'rib_left_{i}' for i in range(1, 13)], 1, 0.7),
 ('esternon', 'Esternón', 'oseo', 'bone', '#e6dcc3', ['sternum'], 1, 0.7), ('cartilagos_costales', 'Cartílagos costales', 'oseo', 'collecting', '#d7d2bd', ['costal_cartilages'], 1, 0.8),
 ('escapulas', 'Escápulas', 'oseo', 'bone', '#e6dcc3', ['scapula_left', 'scapula_right'], 1, 0.7),
 # muscular
 ('autoctono_der', 'Paravertebrales derechos', 'muscular', 'muscle', '#9a3a32', ['autochthon_right'], 2, 1.0), ('autoctono_izq', 'Paravertebrales izquierdos', 'muscular', 'muscle', '#9a3a32', ['autochthon_left'], 2, 1.0),
 ('psoas_der', 'Iliopsoas derecho', 'muscular', 'muscle', '#a8433a', ['iliopsoas_right'], 2, 1.0), ('psoas_izq', 'Iliopsoas izquierdo', 'muscular', 'muscle', '#a8433a', ['iliopsoas_left'], 2, 1.0),
 ('gluteo_mayor_der', 'Glúteo mayor derecho', 'muscular', 'muscle', '#8c322c', ['gluteus_maximus_right'], 2, 1.0), ('gluteo_mayor_izq', 'Glúteo mayor izquierdo', 'muscular', 'muscle', '#8c322c', ['gluteus_maximus_left'], 2, 1.0),
 ('gluteo_medio_der', 'Glúteo medio derecho', 'muscular', 'muscle', '#a8433a', ['gluteus_medius_right'], 2, 1.0), ('gluteo_medio_izq', 'Glúteo medio izquierdo', 'muscular', 'muscle', '#a8433a', ['gluteus_medius_left'], 2, 1.0),
 ('gluteo_menor_der', 'Glúteo menor derecho', 'muscular', 'muscle', '#b64d44', ['gluteus_minimus_right'], 1, 0.9), ('gluteo_menor_izq', 'Glúteo menor izquierdo', 'muscular', 'muscle', '#b64d44', ['gluteus_minimus_left'], 1, 0.9),
]
# explosión: separación radial desde el eje del cuerpo (mm)
EXPL = {'digestivo': 70, 'urinario': 60, 'vascular': 35, 'cardiaco': 70, 'respiratorio': 90, 'nervioso': -30, 'oseo': 55, 'muscular': 85}
out_defs, out_meshes, stats = [], {}, []
body_c = np.argwhere(body[::4, ::4, ::4]).mean(0) * [4, 4 * SP, 4 * SP]; ax_x = float(body_c[2] - cx); ax_z = float(-body_c[1] - cy)
def add(id, label, system, tex, color, m, **kw):
    if m is None or len(m.faces) < 8: print('  vacío:', id); return
    c = m.vertices.mean(0); d = np.array([c[0] - ax_x, 0.0, c[2] - ax_z]); d = d / (np.linalg.norm(d) + 1e-6)
    ex = [round(float(x), 1) for x in d * EXPL.get(system, 50)]
    if system == 'nervioso': ex = [0.0, 0.0, -35.0]
    out_defs.append(dict(id=id, label=label, system=system, tex=tex, color=color, explode_mm=ex, auto=True, default_visible=False, **kw)); out_meshes[id] = m
    stats.append(dict(id=id, tris=int(len(m.faces)), verts=int(len(m.vertices)), bounds_mm=np.round(m.bounds, 1).tolist()))
for id, label, system, tex, color, names, ds, sg in CAT:
    mask = M(*names); vol_ml = float(mask.sum() * SP * SP / 1000)
    if vol_ml < 0.3: print('  omitido (sin volumen):', id, round(vol_ml, 2)); continue
    tgt = int(np.clip(np.sqrt(vol_ml) * 330, 2200, 24000))
    add(id, label, system, tex, color, mesh_mask(mask, ds=ds, sigma=sg, target=tgt), volume_ml=round(vol_ml, 1)); print(f'  {id}: {vol_ml:.0f} mL -> {len(out_meshes[id].faces) if id in out_meshes else 0} tris')

# ---- cuerpo: piel (envolvente) y grasa subcutánea / visceral por HU ----
d2 = 2; vh = v[::d2, ::d2, ::d2]; bh = ndi.binary_fill_holes(body[::d2, ::d2, ::d2]); sh = seg[::d2, ::d2, ::d2]
def Mh(*names): return np.isin(sh, [NAME2ID[n] for n in names])
fat = (vh > -190) & (vh < -30) & bh
dist = ndi.distance_transform_edt(bh, sampling=(1.0 * d2, SP * d2, SP * d2))  # mm hasta la superficie, 3D
organs_seed = Mh('liver', 'spleen', 'stomach', 'pancreas', 'kidney_left', 'kidney_right', 'adrenal_gland_left', 'adrenal_gland_right', 'small_bowel', 'colon', 'duodenum', 'urinary_bladder', 'prostate', 'gallbladder', 'iliopsoas_left', 'iliopsoas_right', 'autochthon_left', 'autochthon_right', 'aorta', 'inferior_vena_cava') | np.isin(sh, [NAME2ID[n] for n in VERT + ['sacrum']])
zr = np.where(Mh('urinary_bladder', 'prostate', 'liver', 'kidney_left').any(axis=(1, 2)))[0]; zlo, zhi = zr.min(), zr.max()
visc = np.zeros_like(fat)
from skimage.morphology import convex_hull_image
for k in range(zlo, zhi + 1):
    s2 = organs_seed[k]
    if s2.sum() > 30: visc[k] = convex_hull_image(s2) & fat[k]
visc = ndi.binary_opening(visc, iterations=1)
subc = fat & ~ndi.binary_dilation(visc, iterations=2) & (dist < 40)
subc = ndi.binary_opening(subc, iterations=1)
# las máscaras de cuerpo están en rejilla d2: se mallan directamente en esa rejilla (spacing x2)
def mesh_h(mask_h, sigma, target, level=0.5, keep=0.02, taubin=8):
    lab, n = ndi.label(mask_h, structure=np.ones((3, 3, 3)))
    if n > 1: sz = ndi.sum(mask_h, lab, range(1, n + 1)); mask_h = np.isin(lab, np.where(sz >= max(sz.max() * keep, 50))[0] + 1)
    idx = np.argwhere(mask_h); lo = np.maximum(idx.min(0) - 3, 0); hi = np.minimum(idx.max(0) + 4, mask_h.shape)
    sub = np.pad(ndi.gaussian_filter(mask_h[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]].astype(np.float32), sigma), 2)
    vs, fs, _, _ = measure.marching_cubes(sub, level, spacing=(1.0 * d2, SP * d2, SP * d2))
    vs = vs - np.array([2.0 * d2, 2 * SP * d2, 2 * SP * d2]) + np.array([lo[0] * d2 * 1.0, lo[1] * d2 * SP, lo[2] * d2 * SP])
    m = trimesh.Trimesh(to_app(vs), fs[:, [0, 2, 1]], process=True)
    if target and len(m.faces) > target: m = m.simplify_quadric_decimation(face_count=int(target))
    trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=0.53, iterations=taubin); m.fix_normals(); return m
for id, label, color, tex, mask_h, sg, tgt, kw in [
    ('piel', 'Piel (envolvente del cuerpo)', '#d9a98f', 'skin', bh, 1.2, 26000, {'shell': True}),
    ('grasa_subcutanea', 'Grasa subcutánea (por HU, aprox.)', '#f0d36e', 'fat', subc, 1.4, 30000, {'shell': True}),
    ('grasa_visceral', 'Grasa visceral (por HU, aprox.)', '#f0c24a', 'fat', visc, 1.4, 24000, {'shell': True})]:
    m = mesh_h(mask_h, sg, tgt); add(id, label, 'cuerpo', tex, color, m, volume_ml=round(float(mask_h.sum() * (d2 ** 3) * SP * SP / 1000), 0), **kw); print('  ', id, len(m.faces), 'tris')
for dd in out_defs:
    if dd['id'] == 'piel': dd['explode_mm'] = [0, 0, 0]
    if dd['id'].startswith('grasa'): dd['explode_mm'] = [0, 0, 0]
    if dd['id'] != 'piel' and dd['system'] == 'cuerpo': dd['default_visible'] = False

# ---- GLB por sistema (sin normales: el visor las calcula), gzip ----
files = {}
for sysname in sorted({d['system'] for d in out_defs}):
    sc = trimesh.Scene()
    for d in out_defs:
        if d['system'] == sysname:
            m = out_meshes[d['id']].copy(); m.visual = trimesh.visual.ColorVisuals(m); sc.add_geometry(m, node_name=d['id'], geom_name=d['id'])
    raw = sc.export(file_type='glb'); gz = gzip.compress(raw, 9)
    fn = f'anat_{sysname}.glb.gz'; open(f'{OUT}/{fn}', 'wb').write(gz); files[sysname] = fn
    for d in out_defs:
        if d['system'] == sysname: d['mesh'] = {'file': fn, 'node': d['id']}
    print(f'  GLB {sysname}: {len(raw)/1e6:.2f} MB -> gz {len(gz)/1e6:.2f} MB')
tot = sum(os.path.getsize(f'{OUT}/{f}') for f in files.values())
json.dump({'segmentation': os.path.basename(segfile), 'organs': out_defs, 'files': files, 'stats': stats, 'checks': checks, 'total_gz_bytes': tot,
           'fat_ml': {'subcutanea': round(float(subc.sum() * d2 ** 3 * SP * SP / 1000), 0), 'visceral': round(float(visc.sum() * d2 ** 3 * SP * SP / 1000), 0)}}, open(f'{OUT}/anatomy.json', 'w'), ensure_ascii=False, indent=1)
print(f'listo: {len(out_defs)} estructuras, {sum(s["tris"] for s in stats)} triángulos, {tot/1e6:.2f} MB gz, {time.time()-t0:.0f}s')

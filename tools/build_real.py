#!/usr/bin/env python3
"""Construye el caso REAL cifrado a partir de los datos locales (fuera del repo).
Entrada : /workspace/tomo  (STL en mm, vol.npy HU int16, zs.npy, máscaras de riñón)
Salida  : /workspace/_private_ar_medico/*  (texto plano intermedio; NUNCA se versiona)
          El cifrado lo hace tools/build_site.py (AR_MEDICO_PASSWORD + CASE_PASSWORD por entorno; nunca versionar contraseñas)
La contraseña se lee de AR_MEDICO_PASSWORD y no se imprime ni se registra.
"""
import os, sys, json, gzip, io, hashlib, secrets
import numpy as np, trimesh
from scipy import ndimage as ndi
from skimage import measure

SRC = '/workspace/tomo'; PRIV = '/workspace/_private_ar_medico'; OUT = os.path.join(os.path.dirname(__file__), '..', 'real')
os.makedirs(PRIV, exist_ok=True); os.makedirs(OUT, exist_ok=True)
SP = 0.86706640625            # mm/píxel (DICOM PixelSpacing, serie 2); espaciado z = 1 mm (zs.npy)
ITER = 1_000_000

v = np.load(f'{SRC}/vol.npy', mmap_mode='r'); zs = np.load(f'{SRC}/zs.npy')
kR = np.load(f'{SRC}/kR.npy', mmap_mode='r'); kL = np.load(f'{SRC}/kL.npy', mmap_mode='r')
assert v.shape == (552, 512, 512) and np.allclose(np.diff(zs), 1.0)

# --- geometría: malla del estudio (x=col*SP [izq+], y=-fila*SP [anterior+], z=índice de corte [cabeza+]) -> app (x izq, y arriba, z anterior)
bones = trimesh.load(f'{SRC}/modelo3d/huesos.stl')
cx = float((bones.bounds[0][0] + bones.bounds[1][0]) / 2); cy = float(-(bones.bounds[0][1] + bones.bounds[1][1]) / 2) * -1; cz = 275.0
cy = float((bones.bounds[0][1] + bones.bounds[1][1]) / 2)
def vox2app(z, r, c):          # índices de volumen (corte, fila, columna) -> mm app
    return [c * SP - cx, z - cz, -r * SP - cy]
def to_app(m):
    m = m.copy(); V = np.asarray(m.vertices)
    m.vertices = np.column_stack([V[:, 0] - cx, V[:, 2] - cz, V[:, 1] - cy]); m.faces = np.asarray(m.faces)[:, [0, 2, 1]]  # reflexión -> invertir orientación
    return m

def prep(m, smooth=0, target=None):
    m = to_app(m); m.merge_vertices(); m.remove_unreferenced_vertices()
    if target and len(m.faces) > target: m = m.simplify_quadric_decimation(face_count=target)
    if smooth: trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=0.53, iterations=smooth)
    m.fix_normals(); return m

meshes = {}
meshes['rinon_derecho'] = prep(trimesh.load(f'{SRC}/modelo3d/rinon_derecho.stl'), smooth=12, target=45000)
meshes['rinon_izquierdo'] = prep(trimesh.load(f'{SRC}/modelo3d/rinon_izquierdo.stl'), smooth=12, target=45000)
meshes['huesos'] = prep(bones, smooth=3, target=140000)
calc = to_app(trimesh.load(f'{SRC}/modelo3d/calculos_renales.stl')); calc.merge_vertices()
parts = calc.split(only_watertight=False)
R = [p for p in parts if p.centroid[0] < 0]; L = [p for p in parts if p.centroid[0] >= 0]
meshes['calculos_derecho'] = trimesh.util.concatenate(R); meshes['calculos_izquierdo'] = trimesh.util.concatenate(L)
meshes['calcificacion_extrarrenal'] = prep(trimesh.load(f'{SRC}/modelo3d/calcificacion_extrarrenal.stl'), smooth=4)

# calcificación de pared abdominal: segmentada del volumen (>200 UH) alrededor del punto reportado (corte 354, fila 302, col 95)
z0, r0, c0 = 354, 302, 95; W = 14
sub = np.asarray(v[z0 - W:z0 + W + 1, r0 - W:r0 + W + 1, c0 - W:c0 + W + 1]).astype(np.float32)
lab, n = ndi.label(sub > 200, structure=np.ones((3, 3, 3))); l = lab[W, W, W]
assert l > 0, 'sin componente en el punto reportado'
comp = ndi.gaussian_filter((lab == l).astype(np.float32), 0.7); comp = np.pad(comp, 2)
vs, fs, ns, _ = measure.marching_cubes(comp, 0.35, spacing=(1.0, SP, SP))
vs = vs - np.array([2.0, 2 * SP, 2 * SP]) + np.array([z0 - W, (r0 - W) * SP, (c0 - W) * SP])   # (z, fila*SP, col*SP)
wall = trimesh.Trimesh(np.column_stack([vs[:, 2] - cx, vs[:, 0] - cz, -vs[:, 1] - cy]), fs[:, [0, 2, 1]], process=True)
# (corrección del urólogo) el foco de (354,302,95) NO es calcificación: es la punta de la costilla flotante derecha (hueso normal)
idx = np.argwhere(lab == l); wall_ext = ((idx.max(0) - idx.min(0) + 1) * [1, SP, SP]).round(1).tolist()
wall_hu = int(sub[lab == l].max())


def mask_mesh(mask, z_lo, r_lo, c_lo, smooth=0.8, level=0.35):
    """malla (ejes app, mm) de una máscara 3D cuyo origen de vóxel es (z_lo, r_lo, c_lo)"""
    m = np.pad(ndi.gaussian_filter(mask.astype(np.float32), smooth), 2)
    vs, fs, ns, _ = measure.marching_cubes(m, level, spacing=(1.0, SP, SP))
    vs = vs - np.array([2.0, 2 * SP, 2 * SP]) + np.array([z_lo, r_lo * SP, c_lo * SP])
    return trimesh.Trimesh(np.column_stack([vs[:, 2] - cx, vs[:, 0] - cz, -vs[:, 1] - cy]), fs[:, [0, 2, 1]], process=True)

# calcificación cardíaca (actualización 2): cortes 473-476, >250 UH, componente aislado cerca de (z474, fila 234, col 302)
hz0, hr0, hc0 = 466, 212, 268
hsub = np.asarray(v[hz0:486, hr0:258, hc0:325]).astype(np.float32); hlab, hn = ndi.label(hsub > 200, structure=np.ones((3, 3, 3)))
hl = hlab[474 - hz0, 234 - hr0, 305 - hc0]
if hl == 0:  # el vóxel exacto puede quedar fuera: tomar el componente más cercano
    hi_ = np.argwhere(hlab > 0); k = np.argmin(np.linalg.norm((hi_ - [474 - hz0, 234 - hr0, 305 - hc0]) * [1, SP, SP], axis=1)); hl = hlab[tuple(hi_[k])]
hcomp = hlab == hl; hidx = np.argwhere(hcomp); assert 100 < len(hidx) < 600, len(hidx)
heart_hu = int(hsub[hcomp].max()); hpk = np.argwhere(hsub == heart_hu); hpk = hpk[hcomp[tuple(hpk.T)]][0]
hpts = hidx * [1, SP, SP]; _, _, hvt = np.linalg.svd(hpts - hpts.mean(0), full_matrices=False); heart_len = float(np.ptp((hpts - hpts.mean(0)) @ hvt[0]))
hk = np.argmin(np.linalg.norm((hidx + [hz0, hr0, hc0] - [474, 234, 305]) * [1, SP, SP], axis=1)); heart_c = hidx[hk] + [hz0, hr0, hc0]   # voxel de la calcificación más cercano al ancla del urólogo (474,234,305)
heart_end = (np.array([472, 229, 314]), np.array([478, 247, 280])); heart_path = float(np.linalg.norm((heart_end[1] - heart_end[0]) * [1, SP, SP])); heart_z = (int(hidx[:, 0].min() + hz0), int(hidx[:, 0].max() + hz0))
meshes['calcificacion_cardiaca'] = mask_mesh(hcomp, hz0, hr0, hc0, smooth=0.6, level=0.3)

# vesícula biliar (actualización 2): serie 2, cortes ≈380-414, filas ≈206-260, columnas ≈144-186; contenido 12-20 UH (bilis); componente conectado de 0-32 UH
gz0, gz1, gr0, gr1, gc0, gc1 = 380, 415, 206, 261, 144, 187
gsub = np.asarray(v[gz0:gz1, gr0:gr1, gc0:gc1]).astype(np.float32); gsm = ndi.gaussian_filter(gsub, 1.2)
gm = ndi.binary_opening((gsm > 0) & (gsm < 32), structure=ndi.generate_binary_structure(3, 1), iterations=3)
glab, gn = ndi.label(gm); gl = glab[396 - gz0, 233 - gr0, 165 - gc0]; assert gl > 0, 'la vesícula no contiene el punto reportado'
gcomp = ndi.binary_fill_holes(glab == gl); gidx = np.argwhere(gcomp)
gb_ml = float(gcomp.sum() * SP * SP / 1000); gb_ext = ((gidx.max(0) - gidx.min(0) + 1) * [1, SP, SP]).round(0).tolist()
gb_hu = (float(gsub[gcomp].mean()), float(np.percentile(gsub[gcomp], 5)), float(np.percentile(gsub[gcomp], 95)))
gb_c = gidx.mean(0) + [gz0, gr0, gc0]
meshes['vesicula'] = mask_mesh(gcomp, gz0, gr0, gc0, smooth=1.0, level=0.45)
gb_core = ndi.binary_erosion(gcomp, iterations=3); gb_core_hu = float(gsub[gb_core].mean())

# niveles vertebrales (actualización 2): z de los centros de cuerpo según los discos detectados en el volumen (ajuste lineal a la imagen sagital del urólogo, residuo <= 5 mm)
SPINE = [('T8', 553, None), ('T9', 531, None), ('T10', 507, None), ('T11', 480, 314), ('T12', 454, 276), ('L1', 425, 257), ('L2', 394, 281), ('L3', 363, 269), ('L4', 331, 263), ('L5', 298, 268)]
cent = {}; prev = None
for zz in range(250, 552):
    ss = np.asarray(v[zz, 250:440, 225:295]).astype(np.float32); mm_ = ndi.binary_opening(ss > 140, iterations=3); ll, nn = ndi.label(mm_); best = None
    for i in range(1, nn + 1):
        ii = np.argwhere(ll == i)
        if len(ii) < 300: continue
        r_, c_ = ii.mean(0) + [250, 225]
        if prev is not None and abs(r_ - prev[0]) > 25: continue
        if best is None or r_ < best[0]: best = (r_, c_)
    if best: cent[zz] = best; prev = best
def spine_pos(zc):
    k = min(cent, key=lambda q: abs(q - zc)); return vox2app(zc, cent[k][0], cent[k][1])
_SL = '/workspace/_private_ar_medico/anatomy/spine_levels.json'
spine_levels = json.load(open(_SL)) if os.path.exists(_SL) else [dict(label=n_, z_slice=zc, hu_trabecular=hu_, position_mm=[round(p, 2) for p in spine_pos(zc)]) for n_, zc, hu_ in SPINE]

# foco cálcico peripancreático/duodenal (lectura del urólogo, 402/256/235): esfera de ~3 mm sobre el voxel (356 UH)
# malla = vóxeles reales de la TC (>200 UH) del componente que contiene el máximo (356 UH); nada de esferas ni formas aproximadas
pz0, pr0, pc0 = 392, 246, 224; psub = np.asarray(v[pz0:414, pr0:268, pc0:246]).astype(np.float32); plab, pn = ndi.label(psub > 200, structure=np.ones((3, 3, 3)))
_mx = np.unravel_index(np.argmax(np.where(np.abs(np.indices(psub.shape)[0] - (402 - pz0)) + np.abs(np.indices(psub.shape)[1] - (256 - pr0)) + np.abs(np.indices(psub.shape)[2] - (235 - pc0)) <= 4, psub, -1e9)), psub.shape)
assert psub[_mx] == 356 and plab[_mx] > 0
meshes['calcificacion_pancreatica'] = mask_mesh(plab == plab[_mx], pz0, pr0, pc0, smooth=0.6, level=0.3)
H9_VOX = int((plab == plab[_mx]).sum())

# --- vía urinaria completa (urólogo: /workspace/tomo/modelo3d/via_urinaria; mismo sistema de coordenadas que los STL previos -> to_app) ---
VU = f'{SRC}/modelo3d/via_urinaria'; vload = lambda n: trimesh.load(f'{VU}/{n}.stl')
meshes['rinon_derecho'] = prep(vload('rinon_derecho'), smooth=4, target=60000)      # segmentación más completa (146 mL / 172 mL)
meshes['rinon_izquierdo'] = prep(vload('rinon_izquierdo'), smooth=4, target=60000)
meshes['vejiga'] = prep(vload('vejiga'), smooth=3, target=40000)
meshes['prostata'] = prep(vload('prostata'), smooth=3, target=30000)
meshes['pelvis_renal_der'] = prep(vload('pelvis_renal_der_probable')); meshes['pelvis_renal_izq'] = prep(vload('pelvis_renal_izq_probable'))
meshes['ureter_der'] = prep(vload('ureter_der_observado')); meshes['ureter_izq'] = prep(vload('ureter_izq_observado'))
meshes['calcificaciones_prostata'] = prep(vload('calcificaciones_prostata')); meshes['calcificacion_periprostatica_der'] = prep(vload('calcificacion_periprostatica_der'))
# foco dudoso (corte 350, 2 vóxeles, 191 UH): no está en el STL; se malla directamente de los vóxeles reales (>150 UH) de la TC
fz0, fr0, fc0 = 342, 325, 167; fsub = np.asarray(v[fz0:359, fr0:342, fc0:184]).astype(np.float32); flab, fn = ndi.label(fsub > 150, structure=np.ones((3, 3, 3)))
fl = flab[350 - fz0, 333 - fr0, 175 - fc0]
if fl == 0:
    fi_ = np.argwhere(flab > 0); fk = np.argmin(np.linalg.norm((fi_ - [350 - fz0, 333 - fr0, 175 - fc0]) * [1, SP, SP], axis=1)); fl = flab[tuple(fi_[fk])]
FOCO_VOX = int((flab == fl).sum()); FOCO_HU = int(fsub[flab == fl].max()); print('foco dudoso: vóxeles', FOCO_VOX, 'HU máx', FOCO_HU)
assert FOCO_VOX <= 6 and 185 <= FOCO_HU <= 195, 'el foco dudoso no coincide con la lectura (2 vóxeles, 191 UH)'
meshes['foco_dudoso_renal_der'] = mask_mesh(flab == fl, fz0, fr0, fc0, smooth=0.6, level=0.3)

# --- hallazgos: posiciones a partir de los índices reportados (verificadas contra el volumen) ---
def peaks(mask, a, b, thr=300):
    sub = np.asarray(v[a:b + 1]); m = ndi.binary_dilation(np.asarray(mask[a:b + 1]).astype(bool), iterations=3)
    lab, n = ndi.label((sub > thr) & m, structure=np.ones((3, 3, 3))); out = {}
    for i in range(1, n + 1):
        ii = np.argwhere(lab == i); vals = sub[lab == i]; k = int(np.argmax(vals)); zz, rr, cc = ii[k]
        out[int(zz + a)] = (int(zz + a), int(rr), int(cc), int(vals.max()))
    return out
pR = peaks(kR, 340, 400); pL = peaks(kL, 360, 395)
A, B1, B2, LL = pR[360], pR[384], pR[390], pL[378]
assert (A[3], B1[3], B2[3], LL[3]) == (620, 460, 1037, 755), 'los HU no coinciden con lo reportado'
sub = np.asarray(v[285:315, 240:290, 215:250]); lab, n = ndi.label(sub > 500, structure=np.ones((3, 3, 3)))
ii = np.argwhere(lab > 0); lo = ii.min(0) + [285, 240, 215]; hi = ii.max(0) + [285, 240, 215]
xc = (lo + hi) / 2.0; x_hu = int(sub[lab > 0].max()); x_ext = ((hi - lo + 1) * [1, SP, SP]).round(1).tolist()

def f(id, title, organ, loc, pos, size, size_text, hu, hu_text, note, sl, off, **kw):
    d = dict(id=id, type=kw.pop('type', 'litiasis_renal'), title=title, organ=organ, location=loc, position_mm=[round(p, 2) for p in pos],
             size_mm=size, size_text=size_text, hu_max=hu, hu_text=hu_text, note=note, source='interpretacion_ia',
             slice_index={'series': 2, 'index': sl}, callout={'offset_mm': off}, lesion={'kind': 'none'})
    d.update(kw); return d
NB = 'Interpretación por IA de las imágenes; sin reporte radiológico oficial. Medidas aproximadas.'
findings = [
 f('H1', 'Cálculo renal derecho #1 (polo medio-superior)', 'rinon_derecho', 'Riñón derecho (cáliz no precisado) · corte 360', vox2app(*A[:3]), 2.5, '≈ 2–3 mm', 620, '≈ 620 UH máx.', 'No obstructivo; sin hidronefrosis. ' + NB, 360, [-70, 18, 40]),
 f('H2', 'Cálculo renal derecho #2', 'rinon_derecho', 'Riñón derecho (cáliz no precisado) · corte 384', vox2app(*B1[:3]), 3.5, '≈ 3.5 mm', 460, '≈ 460 UH máx.', 'Los litos #2 (corte 384) y #3 (corte 390) distan ≈ 11 mm entre sí: probablemente son dos litos distintos. No obstructivo. ' + NB, 384, [-70, 5, 40]),
 f('H3', 'Cálculo renal derecho #3', 'rinon_derecho', 'Riñón derecho (cáliz no precisado) · corte 390', vox2app(*B2[:3]), 3.5, '≈ 3.5 mm', 1037, '≈ 1,037 UH máx.', 'Los litos #2 (corte 384) y #3 (corte 390) distan ≈ 11 mm entre sí: probablemente son dos litos distintos. No obstructivo. ' + NB, 390, [-70, -8, 40]),
 f('H4', 'Cálculo renal izquierdo', 'rinon_izquierdo', 'Riñón izquierdo (cáliz no precisado) · corte 378', vox2app(*LL[:3]), 2.0, '≈ 2 mm', 755, '≈ 755 UH máx.', 'No obstructivo; sin hidronefrosis. ' + NB, 378, [70, 10, 40]),
 f('H5', 'Calcificación extrarrenal (mesenterio / asa)', 'calcificacion_extrarrenal', 'Mesenterio o dentro de un asa, a la derecha de la línea media, nivel lumbar bajo · cortes ≈ 293–304 (punto 298, 268, 230)', vox2app(*xc), 10, '≈ 1 cm', 1516, 'hasta ≈ 1,516 UH',
   'Cúmulo de calcificaciones de ≈ 10 mm fuera de la vía urinaria (hasta ≈ 1,516 UH; en el volumen se midieron ≈ 1,410 UH en el componente conectado). Puede ser un ganglio mesentérico calcificado o contenido intestinal. ' + NB, 298, [-75, -20, 60], type='calcificacion_extrarrenal'),
]
findings += [
 f('H7', 'Vesícula biliar · sin litos', 'vesicula', 'Hipocondrio derecho, bajo el hígado · cortes ≈ 380–414 (corte 396, filas ≈ 208–258, columnas ≈ 146–183)', vox2app(*gb_c), [40, 30, 35], '≈ 4 × 3 × 3.5 cm', None, '≈ 12–20 UH (bilis)',
   'No distendida, contenido homogéneo de ~12–20 UH (bilis normal), sin litos calcificados ni inflamación de la grasa vecina. Limitación: una TC simple no descarta litos de colesterol no calcificados; ultrasonido si hay síntomas. ' + NB, 396, [75, 45, 40], type='vesicula'),
 f('H8', 'Calcificación cardíaca (borde inferolateral del corazón)', 'calcificacion_cardiaca', 'Borde inferolateral del corazón (lado izquierdo) · cortes 472–478, de (472,229,314) a (478,247,280); ancla (474,234,305)', vox2app(*heart_c), 33, '≈ 33 mm de trayecto', heart_hu, f'≈ {heart_hu} UH máx.',
   'PRIORIDAD: calcificación lineal de ≈ 33 mm de trayecto; favorece una arteria coronaria distal (confianza media); menos probable pericardio o anillo mitral. TC no sincronizada: no cuantificable. Cardiología/medicina interna, perfil de lípidos y valorar score de calcio coronario. ' + NB, 475, [80, 30, 55], type='calcificacion_cardiaca', priority=True),

 f('H9', 'Foco cálcico peripancreático / duodenal', 'calcificacion_pancreatica', 'Región de la cabeza del páncreas / bulbo duodenal · corte 402, fila 256, columna 235', vox2app(402, 256, 235), 3, '≈ 3 mm', 356, '≈ 356 UH máx.',
   'Foco puntiforme de origen incierto (confianza media): puede ser un ganglio calcificado, una calcificación vascular o un resto en el bulbo duodenal. Sin relevancia clínica evidente; valorar si hay síntomas. ' + NB, 402, [70, 10, 50], type='calcificacion_extrarrenal'),
]
findings += [
 f('H10', 'Foco denso dudoso en el seno renal derecho', 'foco_dudoso_renal_der', 'Seno renal derecho · corte 350, fila 333, columna 175 (2 vóxeles)', vox2app(350, 333, 175), 1.5, '≈ 1–2 mm (2 vóxeles)', 191, '≈ 191 UH máx.',
   'Foco de solo 2 vóxeles a 191 UH junto a los cálculos del riñón derecho: dudoso (confianza baja), demasiado pequeño para confirmarse como lito. ' + NB, 350, [-70, 30, 40], type='litiasis_renal', confidence={'level': 'baja', 'score': None}),
 f('H11', 'Microcalcificaciones de la próstata (2)', 'calcificaciones_prostata', 'Próstata · cortes 121 (fila 313, col. 257) y 127 (fila 308, col. 255)', vox2app(124, 310, 256), 1.5, '1–2 mm cada una', 329, '329 y 228 UH máx.',
   'Dos microcalcificaciones puntiformes de 1–2 mm dentro de la próstata (cortes 121 y 127): hallazgo benigno frecuente. ' + NB, 121, [70, -10, 40], type='calcificacion_extrarrenal', confidence={'level': 'media', 'score': None}),
 f('H12', 'Punto calcificado periprostático derecho', 'calcificacion_periprostatica_der', 'Borde anterior derecho de la próstata / músculo obturador · corte 121, fila 291, columna 229', vox2app(121, 291, 229), 2, '≈ 2 mm', 270, '≈ 270 UH máx.',
   'Punto de ≈ 2 mm de significado incierto (posible flebolito diminuto; confianza baja). ' + NB, 121, [-70, -10, 40], type='calcificacion_extrarrenal', confidence={'level': 'baja', 'score': None}),
]
with open(f'{PRIV}/positions_check.json', 'w') as fh: json.dump({'A': A, 'B1': B1, 'B2': B2, 'L': LL, 'x_center_vox': xc.tolist(), 'x_ext_mm': x_ext, 'x_hu': x_hu, 'wall_ext_mm': wall_ext, 'wall_hu': wall_hu, 'heart': {'z': heart_z, 'hu': heart_hu, 'len_mm': round(heart_len, 1), 'center_vox': heart_c.tolist()}, 'gallbladder': {'ml': round(gb_ml, 1), 'ext_mm': gb_ext, 'hu_mean_p5_p95': gb_hu, 'core_hu': gb_core_hu, 'center_vox': gb_c.tolist()}, 'spine': spine_levels}, fh)

# --- verificación: ¿caen sobre las mallas? ---
chk = []
def nearest(m, p): return float(np.min(np.linalg.norm(np.asarray(m.vertices) - p, axis=1)))
def inside_mask(mask, z, r, c): return bool(np.asarray(mask[z, r, c]))
host_mesh = {'H10': 'foco_dudoso_renal_der', 'H11': 'calcificaciones_prostata', 'H12': 'calcificacion_periprostatica_der', 'H7': 'vesicula', 'H9': 'calcificacion_pancreatica', 'H8': 'calcificacion_cardiaca', 'H1': 'calculos_derecho', 'H2': 'calculos_derecho', 'H3': 'calculos_derecho', 'H4': 'calculos_izquierdo', 'H5': 'calcificacion_extrarrenal', 'H6': 'calcificacion_pared'}
vox = {'H1': A, 'H2': B1, 'H3': B2, 'H4': LL}
for fd in findings:
    p = np.array(fd['position_mm']); d = nearest(meshes[host_mesh[fd['id']]], p)
    row = {'id': fd['id'], 'dist_a_malla_de_calculo_mm': round(d, 2)}
    if fd['id'] in vox:
        z, r, c, h = vox[fd['id']]; mk = kR if fd['id'] != 'H4' else kL
        row['dentro_mascara_rinon'] = inside_mask(mk, z, r, c); row['hu_en_voxel'] = int(v[z, r, c])
        km = meshes['rinon_derecho' if fd['id'] != 'H4' else 'rinon_izquierdo']
        row['dist_a_malla_rinon_mm'] = round(nearest(km, p), 2)
        try: row['dentro_malla_rinon_suavizada'] = bool(km.contains([p])[0])
        except Exception as e: row['dentro_malla_rinon_suavizada'] = None
    chk.append(row)
json.dump(chk, open(f'{PRIV}/mesh_check.json', 'w'), indent=1)

# --- GLB del modelo (nodo por órgano, mm, ejes de la app) ---
sc = trimesh.Scene()
for k, m in meshes.items():
    m = m.copy(); _ = m.vertex_normals; sc.add_geometry(m, node_name=k, geom_name=k)
glb = sc.export(file_type='glb'); open(f'{PRIV}/model.glb', 'wb').write(glb)

# --- volumen submuestreado 2x para el panel 2D (axial/coronal/sagital reales) ---
LO, HI = -200.0, 300.0; r0c, c0c = 100, 8; NR, NC = 412, 488
nz, ny, nx = 276, NR // 2, NC // 2
vol8 = np.zeros((nz, ny, nx), np.uint8)
for k in range(nz):
    blk = np.asarray(v[2 * k:2 * k + 2, r0c:r0c + NR, c0c:c0c + NC]).astype(np.float32).reshape(2, ny, 2, nx, 2)
    mean = blk.mean(axis=(0, 2, 4)); mx = blk.max(axis=(0, 2, 4)); out = np.where(mx > 300, mx, mean)   # focos densos conservados por máximo
    vol8[k] = np.clip((out - LO) / (HI - LO) * 255.0, 0, 255).astype(np.uint8)
vgz = gzip.compress(vol8.tobytes(), 9); open(f'{PRIV}/volume.bin.gz', 'wb').write(vgz)
volume = {'file': 'volume.bin.gz', 'encoding': 'gzip-uint8', 'dims': [nx, ny, nz], 'axes': ['+x', '-z', '+y'],
          'spacing_mm': [2 * SP, 2 * SP, 2.0],
          'origin_mm': [round((c0c + 0.5) * SP - cx, 3), round(0.5 - cz, 3), round(-(r0c + 0.5) * SP - cy, 3)],   # [x, y, z] app del vóxel (0,0,0)
          'window_hu': [LO, HI], 'note': 'Submuestreo 2x; focos densos (>300 UH) conservados por máximo.'}

# --- organos y caso ---
def org(id, label, system, tex, color, expl, node=None, **kw):
    d = dict(id=id, label=label, system=system, mesh={'file': 'model.glb', 'node': node or id}, tex=tex, color=color, explode_mm=expl, tex_repeat=[3, 3]); d.update(kw); return d
organs = [
 org('huesos', 'Columna, costillas y pelvis', 'oseo', 'bone', '#e6dcc3', [0, 0, -70]),
 org('rinon_derecho', 'Riñón derecho', 'urinario', 'kidney', '#8a3b30', [-95, 0, -40]),
 org('rinon_izquierdo', 'Riñón izquierdo', 'urinario', 'kidney', '#8a3b30', [95, 0, -40]),
 org('calculos_derecho', 'Cálculos riñón derecho', 'urinario', 'calc', '#f3eee0', [-95, 0, -40], follows='rinon_derecho', slice_only=False),
 org('calculos_izquierdo', 'Cálculos riñón izquierdo', 'urinario', 'calc', '#f3eee0', [95, 0, -40], follows='rinon_izquierdo'),
 org('calcificacion_extrarrenal', 'Calcificación extrarrenal', 'hallazgos', 'calc', '#f3eee0', [0, 0, 60]),
 org('calcificacion_pancreatica', 'Foco cálcico peripancreático', 'hallazgos', 'calc', '#f3eee0', [30, 0, 60]),
 org('vesicula', 'Vesícula biliar', 'digestivo', 'gall', '#7fa84a', [-70, 0, 30]),
 org('calcificacion_cardiaca', 'Calcificación cardíaca', 'hallazgos', 'calc', '#f3eee0', [60, 0, 40]),
 # vía urinaria (urólogo, IA, segmentación real de la TC); confianza y origen por estructura
 org('vejiga', 'Vejiga', 'urinario', 'bladder', '#cf8c8a', [0, 0, 60], confidence='alta', origin='observado', default_visible=False),
 org('prostata', 'Próstata', 'urinario', 'bladder', '#c47a78', [10, 0, -60], confidence='media-alta', origin='observado', default_visible=False),
 org('ureter_der', 'Uréter derecho (tramo observado, cortes 357→323)', 'urinario', 'bladder', '#d9b36a', [-95, 0, -40], confidence='alta (media en los extremos)', origin='observado'),
 org('ureter_izq', 'Uréter izquierdo (tramo observado, cortes 350→323)', 'urinario', 'bladder', '#d9b36a', [95, 0, -40], confidence='alta (media en los extremos)', origin='observado'),
 org('pelvis_renal_der', 'Pelvis renal derecha (probable)', 'urinario', 'bladder', '#c9a066', [-95, 0, -40], confidence='media-baja', origin='probable', follows='rinon_derecho'),
 org('pelvis_renal_izq', 'Pelvis renal izquierda (probable)', 'urinario', 'bladder', '#c9a066', [95, 0, -40], confidence='media-baja', origin='probable', follows='rinon_izquierdo'),
 org('foco_dudoso_renal_der', 'Foco denso dudoso, riñón derecho', 'hallazgos', 'calc', '#f3eee0', [-95, 0, -40], confidence='baja', origin='observado', follows='rinon_derecho'),
 org('calcificaciones_prostata', 'Microcalcificaciones de la próstata', 'hallazgos', 'calc', '#f3eee0', [10, 0, -60], confidence='media', origin='observado', default_visible=False),
 org('calcificacion_periprostatica_der', 'Punto periprostático derecho', 'hallazgos', 'calc', '#f3eee0', [10, 0, -60], confidence='baja', origin='observado', default_visible=False),
]
# Datos de identidad: viven solo en un archivo privado fuera del repo y entran únicamente al payload cifrado
IDENT = json.load(open(f'{PRIV}/identity.json'))
NOTE_OK = 'Sin alteraciones relevantes (interpretación por IA).'
case = {
 'schema': 'atlas-clinico/case@1', 'example': False,
 'case': {'id': 'TC-2026-11-09', 'title': 'Caso real', 'subtitle': 'Microlitiasis renal bilateral · calcificación cardíaca (prioridad) · calcificación mesentérica · foco peripancreático',
   'study': 'TC simple de abdomen, sin contraste', **IDENT,
   'series': 'Serie 2: axial 1.5 mm, kernel Br40, 552 cortes (espaciado 1 mm, píxel 0.867 mm); series 3 coronal y 5 sagital de 3 mm; serie 1 topograma',
   'general_summary': 'Microlitiasis renal bilateral, no obstructiva. Sin hidronefrosis ni litos en los uréteres. Además, una calcificación mesentérica de ≈ 10 mm, un foco cálcico de ≈ 3 mm junto a la cabeza del páncreas y una calcificación lineal de ≈ 33 mm en el borde inferolateral del corazón (prioridad: valoración cardiológica). El foco de la pared abdominal derecha reportado antes es la punta de la costilla flotante derecha (hueso normal).', 'spine_levels': spine_levels,
   'disclaimer': 'Estudio real. Todo hallazgo es interpretación por IA de las imágenes: no hay reporte oficial de radiólogo. Herramienta de visualización, no es dispositivo médico ni diagnóstico.',
   'report_available': False},
 'model': {'units': 'mm', 'axes': 'x=izquierda del paciente, y=craneal, z=anterior', 'transform_matrix': None, 'organs': organs},
 'volume': volume,
 'assets': {'model.glb': 'm.bin', 'volume.bin.gz': 'v.bin'},
 'findings': findings,
 'metrics': [
   {'label': 'Volumen renal derecho', 'value': '≈ 146 mL', 'note': 'segmentación del parénquima (confianza alta); el seno renal queda fuera'},
   {'label': 'Volumen renal izquierdo', 'value': '≈ 172 mL', 'note': 'segmentación del parénquima (confianza alta); el seno renal queda fuera'},
   {'label': 'Vejiga', 'value': '≈ 194 mL', 'note': 'confianza alta; contenido ≈ 22 UH (inespecífico)'},
   {'label': 'Próstata', 'value': '≈ 35 mL', 'note': 'volumen automático (confianza media-alta); puede incluir el borde de las vesículas seminales'}],
 'organ_notes': [
   {'organ': 'higado', 'label': 'Hígado', 'status': 'sin_hallazgos', 'text': 'Unos 58 UH, sin esteatosis. Sin alteraciones relevantes (interpretación por IA).'},
   {'organ': 'bazo', 'label': 'Bazo', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'pancreas', 'label': 'Páncreas', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'suprarrenales', 'label': 'Suprarrenales', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'aorta', 'label': 'Aorta', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'intestino', 'label': 'Intestino', 'status': 'sin_hallazgos', 'text': NOTE_OK + ' (salvo la calcificación H5).'},
   {'organ': 'vejiga', 'label': 'Vejiga', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'prostata', 'label': 'Próstata', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'esqueleto', 'label': 'Columna, sacro, sacroilíacas y caderas', 'status': 'sin_hallazgos', 'text': 'Alineación normal, sin fracturas ni lesiones líticas/blásticas; densidad trabecular normal (T11–L5 de 257 a 314 UH). Posible nódulo de Schmorl de ~5 mm en T11–T12 (confianza baja a media). Ver ficha Columna (interpretación por IA).'},
   {'organ': 'bases_pulmonares', 'label': 'Bases pulmonares', 'status': 'sin_hallazgos', 'text': NOTE_OK},
   {'organ': 'lipomas_quistes', 'label': 'Lipomas y quistes', 'status': 'sin_hallazgos', 'text': 'El paciente refiere bultos; no se identificó ninguno con seguridad (confianza media). La grasa dorsal es delgada, el estudio es en decúbito y los lipomas pequeños o planos pueden no distinguirse o quedar fuera del campo. Se recomienda ultrasonido de partes blandas dirigido (interpretación por IA).'}],
 'limitations': [
   'No hay reporte oficial de radiólogo en el disco del estudio; los puntos de este visor son interpretación por IA, no un diagnóstico médico, y las medidas son aproximadas.',
   'La revisión se hizo con cortes cada ≈ 12 mm, por lo que algo pequeño pudo pasarse.',
   'No se precisó el segmento ni el cáliz exacto de cada lito. Ninguno obstruye y no hay hidronefrosis.',
   'Campo del estudio: desde los muslos proximales hasta T8, el corazón y las bases pulmonares; cuello, columna cervical y músculos esternocleidomastoideos quedan fuera del campo.',
   'La TC simple no descarta litos de colesterol no calcificados en la vesícula, hernias discales ni lesiones ligamentarias (esguinces): ultrasonido o resonancia si hay síntomas.',
   'TC no sincronizada con ECG: la calcificación cardíaca no es cuantificable (no es un score de calcio).',
   'Modelo 3D: solo se segmentaron riñones, vesícula, focos densos y esqueleto; el resto de la anatomía se consulta en los cortes reales del panel 2D.'],
 'review_points': [
   {'text': 'Que un radiólogo emita el reporte oficial y confirme número, tamaño y ubicación calicial de los litos.', 'source': 'interpretacion_ia'},
    {'text': 'Definir la naturaleza de la calcificación mesentérica o intestinal: ganglio calcificado, contenido intestinal u otra cosa.', 'source': 'interpretacion_ia'},
   {'text': 'Foco cálcico de ≈ 3 mm junto a la cabeza del páncreas / bulbo duodenal: origen incierto (ganglio, vaso o resto duodenal); valorar solo si hay síntomas.', 'source': 'interpretacion_ia'},
   {'text': 'Estudio metabólico de litiasis (orina de 24 h, calcio, ácido úrico) e hidratación, a criterio del urólogo.', 'source': 'interpretacion_ia'}],
 'credits': {'model': 'Mallas segmentadas del estudio del paciente (riñones, focos densos, esqueleto) y corte 2D del volumen original. Datos privados.', 'libs': ['three.js r160 (MIT)', '@google/model-viewer 3.5.0 (Apache-2.0)']},
}
open(f'{PRIV}/case.json', 'w').write(json.dumps(case, ensure_ascii=False))

print('Datos privados listos en', PRIV, '-> ahora: python3 tools/build_site.py (AR_MEDICO_PASSWORD y CASE_PASSWORD por entorno)')

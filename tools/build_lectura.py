#!/usr/bin/env python3
"""Integra la lectura órgano por órgano del urólogo (lectura_organos.json, serie 2) con las capas 3D y verifica cada punto
contra la segmentación automática y el volumen. Salida privada: anatomy/reading.json (+ spine_levels.json). Usa el intérprete del venv (nibabel).
Uso: /workspace/_ts_venv/bin/python tools/build_lectura.py"""
import os, json, sys
import numpy as np, nibabel as nib, trimesh
from scipy import ndimage as ndi
from totalsegmentator.map_to_binary import class_map

SRC = '/workspace/tomo'; PRIV = '/workspace/_private_ar_medico'; AN = f'{PRIV}/anatomy'; SEG = f'{PRIV}/seg'
SP = 0.86706640625
bones = trimesh.load(f'{SRC}/modelo3d/huesos.stl'); cx = float((bones.bounds[0][0] + bones.bounds[1][0]) / 2); cy = float((bones.bounds[0][1] + bones.bounds[1][1]) / 2); cz = 275.0
vox2app = lambda z, r, c: [round(c * SP - cx, 2), round(z - cz, 2), round(-r * SP - cy, 2)]
v = np.asarray(np.load(f'{SRC}/vol.npy', mmap_mode='r')); CM = class_map['total']; N2I = {n: k for k, n in CM.items()}
segf = f'{SEG}/out_full.nii' if os.path.exists(f'{SEG}/out_full.nii') else f'{SEG}/out_fast.nii'
seg = np.ascontiguousarray(np.asarray(nib.load(segf).dataobj).transpose(2, 1, 0))
R = json.load(open(f'{SRC}/lectura_organos/lectura_organos.json'))

# ---- niveles vertebrales reales: centro del cuerpo vertebral (mitad anterior de cada máscara) ----
spine = []
LV = ['T8', 'T9', 'T10', 'T11', 'T12', 'L1', 'L2', 'L3', 'L4', 'L5']
HU = {'T11': 314, 'T12': 276, 'L1': 257, 'L2': 281, 'L3': 269, 'L4': 263, 'L5': 268}   # densidad trabecular: lectura del urólogo
for n in LV:
    ii = np.argwhere(seg == N2I['vertebrae_' + n]); rmin, rmax = ii[:, 1].min(), ii[:, 1].max(); body = ii[ii[:, 1] < rmin + 0.5 * (rmax - rmin)]
    z, r, c = body.mean(0); spine.append(dict(label=n, z_slice=int(round(z)), hu_trabecular=HU.get(n), position_mm=vox2app(z, r, c), z_range=[int(ii[:, 0].min()), int(ii[:, 0].max())]))
json.dump(spine, open(f'{AN}/spine_levels.json', 'w'), ensure_ascii=False, indent=1)

# ---- correspondencia lectura -> capas 3D y estructura esperada para verificar ----
VERT = [f'vertebrae_{n}' for n in LV] + ['sacrum', 'vertebrae_S1']
def kv(*names): return list(names)
MAP = [  # (subcadena de «organo», capas 3D, nombres TotalSegmentator esperados (o None), HU esperado (min,max) o None)
 ('Pulmón derecho', ['pulmon_der'], ['lung_upper_lobe_right', 'lung_middle_lobe_right', 'lung_lower_lobe_right'], None), ('Pulmón izquierdo', ['pulmon_izq'], ['lung_upper_lobe_left', 'lung_lower_lobe_left'], None),
 ('Corazón y pericardio', ['corazon'], ['heart'], None), ('Calcificación cardiaca', ['calcificacion_cardiaca', 'corazon'], ['heart'], (200, 2000)),
 ('Hígado – prolongación', ['higado'], ['liver'], None), ('Hígado', ['higado'], ['liver'], None), ('Vesícula biliar', ['vesicula'], None, (-10, 40)), ('Vías biliares', [], None, None),
 ('Bazo', ['bazo'], ['spleen'], None), ('Páncreas – cuerpo', ['pancreas'], ['pancreas'], None), ('Páncreas – cabeza', ['pancreas'], ['pancreas', 'duodenum'], None),
 ('Foco cálcico puntiforme', ['calcificacion_pancreatica'], ['pancreas', 'duodenum'], (200, 2000)),
 ('suprarrenal derecha', ['suprarrenal_der'], ['adrenal_gland_right'], None), ('suprarrenal izquierda', ['suprarrenal_izq'], ['adrenal_gland_left'], None),
 ('Riñón derecho', ['rinon_derecho'], ['kidney_right'], None), ('Riñón izquierdo', ['rinon_izquierdo'], ['kidney_left'], None),
 ('Cálculo renal derecho', ['calculos_derecho'], ['kidney_right'], (300, 2500)), ('Cálculo renal izquierdo', ['calculos_izquierdo'], ['kidney_left'], (300, 2500)),
 ('colector / pelvis renal derecha', ['rinon_derecho'], ['kidney_right'], None), ('colector / pelvis renal izquierda', ['rinon_izquierdo'], ['kidney_left'], None),
 ('Uréteres', [], None, None), ('Vejiga', ['vejiga'], ['urinary_bladder'], None), ('Próstata', ['prostata'], ['prostate'], None), ('Vesículas seminales', [], None, None),
 ('Estómago', ['estomago'], ['stomach'], None), ('Duodeno', ['duodeno'], ['duodenum'], None), ('yeyuno', ['intestino_delgado'], ['small_bowel'], None), ('íleon', ['intestino_delgado'], ['small_bowel'], None),
 ('Colon', ['colon'], ['colon'], None), ('Recto', [], ['colon'], None), ('Apéndice', [], None, None),
 ('Aorta torácica', ['aorta'], ['aorta'], None), ('Aorta abdominal', ['aorta'], ['aorta'], None), ('Vena cava', ['vena_cava_inferior'], ['inferior_vena_cava'], None),
 ('ilíacos comunes (derecho)', ['iliaca_art_der', 'iliaca_ven_der'], ['iliac_artery_right', 'iliac_vena_right'], None), ('ilíacos comunes (izquierdo)', ['iliaca_art_izq', 'iliaca_ven_izq'], ['iliac_artery_left', 'iliac_vena_left'], None),
 ('Ganglio inguinal', [], None, (0, 100)), ('Cadenas ganglionares', [], None, None), ('Mesenterio – calcificación', ['calcificacion_extrarrenal'], None, (300, 2500)), ('Peritoneo', [], None, None),
 ('músculo recto del abdomen', [], None, (0, 100)), ('costilla flotante', ['costillas_der', 'huesos'], ['rib_right_12', 'rib_right_11'], (150, 2500)),
 ('Hernia', [], None, None), ('Psoas derecho', ['psoas_der'], ['iliopsoas_right'], None), ('Psoas izquierdo', ['psoas_izq'], ['iliopsoas_left'], None),
 ('paraespinales derechos', ['autoctono_der'], ['autochthon_right'], None), ('paraespinales izquierdos', ['autoctono_izq'], ['autochthon_left'], None),
 ('Glúteo mayor derecho', ['gluteo_mayor_der'], ['gluteus_maximus_right'], None), ('Glúteo mayor izquierdo', ['gluteo_mayor_izq'], ['gluteus_maximus_left'], None),
 ('Grasa subcutánea', ['grasa_subcutanea'], None, (-190, -30)), ('Grasa visceral', ['grasa_visceral'], None, (-190, -30)),
 ('Columna vertebral', [f'vert_{n}' for n in LV] + ['sacro', 'huesos'], VERT, None), ('Schmorl', ['vert_T11', 'vert_T12'], ['vertebrae_T11', 'vertebrae_T12'], None),
 ('Pelvis ósea', ['sacro', 'cadera_der', 'cadera_izq', 'huesos'], ['sacrum', 'hip_left', 'hip_right', 'vertebrae_S1'], None), ('Costillas', ['costillas_der', 'huesos'], [f'rib_right_{i}' for i in range(1, 13)] + [f'rib_left_{i}' for i in range(1, 13)], None),
 ('femorales derecho', ['femur_der', 'cadera_der'], ['femur_right', 'hip_right'], None), ('femorales izquierdo', ['femur_izq', 'cadera_izq'], ['femur_left', 'hip_left'], None),
 ('Esternón', ['esternon'], ['sternum'], None), ('Genitales', [], None, None),
]
def find(name):
    for sub, ids, exp, hu in MAP:
        if sub in name: return ids, exp, hu
    raise SystemExit('sin mapeo: ' + name)
STATE = {'normal': 'normal', 'hallazgo': 'hallazgo', 'no evaluable': 'no_evaluable', 'normal (variante)': 'variante'}
out = []; bad = []
for k, e in enumerate(R):
    ids, exp, hu = find(e['organo']); st = STATE.get(e['estado'], 'normal'); chk = {}
    if 'Riedel' in e['organo'] or 'variante' in e['estado']: st = 'variante'
    p = e.get('punto_representativo'); pm = None
    if p:
        z, r, c = p['corte'], p['fila'], p['columna']; pm = vox2app(z, r, c); hu_pt = int(v[z, r, c]); lab = int(seg[z, r, c]); name = CM.get(lab, 'fondo') if lab else 'fondo'
        chk = {'etiqueta_en_punto': name, 'hu_en_punto': hu_pt}
        if exp:
            m = np.isin(seg, [N2I[x] for x in exp]) if False else None
            W = 45; z0, r0, c0 = max(z - W, 0), max(r - W, 0), max(c - W, 0); sub = seg[z0:z + W + 1, r0:r + W + 1, c0:c + W + 1]; msk = np.isin(sub, [N2I[x] for x in exp])
            inside = name in exp
            if inside: d = 0.0
            elif msk.any(): d = float(ndi.distance_transform_edt(~msk, sampling=(1.0, SP, SP))[z - z0, r - r0, c - c0])
            else: d = None
            chk.update({'dentro_de_segmentacion': inside, 'distancia_mm_a_segmentacion': None if d is None else round(d, 1)})
            if not inside and (d is None or d > 6): bad.append((e['organo'], name, None if d is None else round(d, 1)))
        if hu:
            chk['hu_esperado'] = list(hu); near = v[max(z - 2, 0):z + 3, max(r - 2, 0):r + 3, max(c - 2, 0):c + 3]; chk['hu_max_vecindad_5vox'] = int(near.max()); chk['hu_ok'] = bool(hu[0] <= (near.max() if hu[0] > 0 else int(v[z, r, c])) <= hu[1])
            if not chk['hu_ok']: bad.append((e['organo'], 'HU', chk['hu_max_vecindad_5vox'] if hu[0] > 0 else hu_pt))
    out.append(dict(idx=k, organo=e['organo'], estado=st, estado_texto=e['estado'], confianza=e.get('confianza'), serie=e.get('serie'), cortes=e.get('cortes'), punto=p, punto_mm=pm, tamano=e.get('tamano_mm'),
                    uh_media=e.get('uh_media'), uh_desv=e.get('uh_desv'), uh_fuente=e.get('uh_fuente'), uh_max=e.get('uh_max'), nota=e.get('nota'), origen=e.get('origen_datos'), capas=ids, comprobacion=chk))
json.dump({'segmentation': os.path.basename(segf), 'items': out}, open(f'{AN}/reading.json', 'w'), ensure_ascii=False, indent=1)
n_in = sum(1 for o in out if o['comprobacion'].get('dentro_de_segmentacion')); n_chk = sum(1 for o in out if 'dentro_de_segmentacion' in o['comprobacion'])
print(f'{len(out)} lecturas; con punto y estructura esperada: {n_chk}; dentro de la segmentación: {n_in}; fuera pero <=6 mm: {sum(1 for o in out if o["comprobacion"].get("dentro_de_segmentacion") is False and (o["comprobacion"].get("distancia_mm_a_segmentacion") or 99) <= 6)}')
print('estados:', {s: sum(1 for o in out if o['estado'] == s) for s in ['normal', 'hallazgo', 'variante', 'no_evaluable']})
print('PUNTOS A REVISAR (fuera >6 mm o HU inesperado):'); [print('  ', b) for b in bad]
print('niveles:', [(s['label'], s['z_slice']) for s in spine])

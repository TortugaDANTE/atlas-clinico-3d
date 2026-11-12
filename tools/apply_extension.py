"""Aplica la extensión clínica privada (revision-clinica-1, del urólogo) al caso real SOLO dentro del build cifrado.
Fuente: EXTENSION_FILE o /workspace/tomo/app_ia/extension_case1_clinica.json (fuera del repo; lleva datos del paciente, nunca se versiona).
Reglas: los textos y medidas ya corregidos del caso NO se pisan; de la extensión se toman review/confidence/evidence/suggested_actions/audit por hallazgo,
el bloque clinical (paciente, consentimiento, antecedentes, laboratorios…), y H6 como hallazgo DESCARTADO (punta de la costilla flotante, con nota). Todo es interpretación IA."""
import os, json, copy
import trimesh

def apply(case, vox2app_fn=None):
    src = os.environ.get('EXTENSION_FILE', '/workspace/tomo/app_ia/extension_case1_clinica.json')
    if not os.path.exists(src): return {'applied': False}
    ext = json.load(open(src)); rep = {'findings': [], 'h6': False, 'review_points': 0, 'clinical_keys': [], 'organ_notes_added': 0}
    case['schema_extension'] = ext.get('schema_extension', 'revision-clinica-1')
    mine = {f['id']: f for f in case['findings']}
    for ef in ext['findings']:
        f = mine.get(ef['id'])
        if f is None: continue
        for k in ('review', 'confidence', 'evidence', 'suggested_actions', 'audit'):
            if k in ef: f[k] = copy.deepcopy(ef[k])
        rep['findings'].append(f['id'])
    h6 = next((f for f in ext['findings'] if f['id'] == 'H6'), None)
    if h6 and 'H6' not in mine:
        h6 = copy.deepcopy(h6)
        if not h6.get('position_mm') and vox2app_fn: h6['position_mm'] = vox2app_fn(354, 302, 95)   # ancla real de la lectura: punta de la costilla flotante derecha
        h6['organ'] = 'huesos'; h6['callout'] = None
        case['findings'].append(h6); rep['h6'] = True
    # puntos a revisar: conservar los del caso (ya corregidos); adjuntar revisión de la extensión si el texto coincide; añadir los que no existan (p. ej. H6 descartada)
    key = lambda t: t[:38].lower()
    em = {key(p['text']): p for p in ext.get('review_points', [])}
    for p in case.get('review_points', []):
        e = em.pop(key(p['text']), None)
        if e and e.get('review'): p['review'] = copy.deepcopy(e['review'])
    for p in em.values(): case['review_points'].append(copy.deepcopy(p)); rep['review_points'] += 1
    # bloque clínico del paciente (no pisa las fichas «documents»)
    cl = case.setdefault('clinical', {})
    for k, v in ext.get('clinical', {}).items():
        if k != 'documents': cl[k] = copy.deepcopy(v); rep['clinical_keys'].append(k)
    # notas por órgano: se conservan las de la lectura; solo se añaden las de la extensión para órganos sin nota
    have = {n.get('organ') for n in case.get('organ_notes', [])}
    for n in ext.get('organ_notes', []):
        if n.get('organ') not in have: case.setdefault('organ_notes', []).append(copy.deepcopy(n)); rep['organ_notes_added'] += 1
    rep['applied'] = True; return rep

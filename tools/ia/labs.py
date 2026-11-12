"""Motor de rangos de laboratorio + parser en español + reglas clínicas (urologo, secc. 7).

Rangos de referencia: adultos genéricos, orientativos, no sustituyen los del laboratorio
que emitió el informe. Si el documento trae su propio rango, se prefiere ese.
Cada valor nace como review.status = propuesta.
"""
from __future__ import annotations
import csv, io, json, re
from .schema import empty_review, finding, now_mexico

# id corto, nombres aceptados, unidad canónica, min, max, loinc, crítico bajo, crítico alto
# Rangos adultos genéricos (documentar siempre como orientativos).
RANGES = [
    ('lab-cr', ['creatinina', 'creat', 'creatinine'], 'mg/dL', 0.70, 1.20, '2160-0', 0.3, 4.0),
    ('lab-bun', ['bun', 'nitrógeno ureico', 'nitrogeno ureico', 'urea nitrogen'], 'mg/dL', 6.0, 20.0, '3094-0', None, 80.0),
    ('lab-urea', ['urea'], 'mg/dL', 16.6, 48.5, '22664-7', None, 150.0),
    ('lab-na', ['sodio', 'sodium', 'na'], 'mmol/L', 136, 144, '2951-2', 120, 160),
    ('lab-k', ['potasio', 'potassium', 'k'], 'mmol/L', 3.6, 5.1, '2823-3', 2.5, 6.0),
    ('lab-cl', ['cloro', 'chloride', 'cl'], 'mmol/L', 97, 110, '2075-0', 80, 130),
    ('lab-glu', ['glucosa', 'glucose'], 'mg/dL', 74, 109, '2345-7', 40, 400),
    ('lab-ca', ['calcio sérico', 'calcio serico', 'calcio', 'calcium'], 'mg/dL', 8.6, 10.2, '17861-6', 6.5, 13.0),
    ('lab-hb', ['hemoglobina', 'hemoglobin', 'hb'], 'g/dL', 12.0, 17.0, '718-7', 7.0, 20.0),
    ('lab-hto', ['hematocrito', 'hematocrit', 'hto'], '%', 36, 54, '4544-3', 20, 65),
    ('lab-leu', ['leucocitos', 'wbc', 'leucocitos en sangre'], '10³/µL', 4.3, 10.3, '6690-2', 1.0, 30.0),
    ('lab-plt', ['plaquetas', 'platelets', 'plt'], '10³/µL', 150, 400, '777-3', 20, 1000),
    ('lab-ego-ph', ['ph urinario', 'ph en orina', 'ph orina', 'ph'], None, 5.0, 7.0, '5803-2', None, None),
    ('lab-ego-dens', ['densidad urinaria', 'densidad', 'gravedad específica'], None, 1.015, 1.025, '2965-2', None, None),
]

NAME2 = {}
for row in RANGES:
    for n in row[1]:
        NAME2[n.lower()] = row

_NUM_RE = re.compile(r'[-+]?\d+(?:[.,]\d+)?')


def _parse_num(v):
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(',', '.')
    if s.lower() in ('negativo', 'neg', 'normal', 'nd', 'n/a', 'na', '—', '-', 'no medido', 'no se midió'):
        return s  # qualitative
    m = _NUM_RE.search(s)
    return float(m.group().replace(',', '.')) if m else s


def _norm_name(s):
    t = ''.join(c for c in (s or '').lower().replace('é', 'e').replace('á', 'a').replace('í', 'i').replace('ó', 'o').replace('ú', 'u') if c.isalnum() or c.isspace())
    return re.sub(r'\s+', ' ', t).strip()


def lookup(nombre):
    n = _norm_name(nombre)
    if n in NAME2:
        return NAME2[n]
    for key, row in NAME2.items():
        if key and (key in n or n in key):
            return row
    return None


def flag_for(valor, rango_min, rango_max, crit_lo, crit_hi):
    v = _parse_num(valor)
    if not isinstance(v, float):
        if isinstance(v, str) and v.lower() in ('negativo', 'neg', 'normal'):
            return 'normal', 'Normal (cualitativo)'
        if valor in (None, ''):
            return 'warn', 'No se midió.'
        return 'info', None
    if crit_lo is not None and v < crit_lo:
        return 'warn', f'Valor crítico bajo ({v})'
    if crit_hi is not None and v > crit_hi:
        return 'warn', f'Valor crítico alto ({v})'
    if rango_min is not None and v < rango_min:
        # en el límite exacto del rango de pH (5–7) se marca border si está en el borde
        if abs(v - rango_min) < 1e-9:
            return 'border', f'Límite inferior del rango ({rango_min}–{rango_max})'
        return 'bajo', f'Por debajo del rango ({rango_min}–{rango_max})'
    if rango_max is not None and v > rango_max:
        if abs(v - rango_max) < 1e-9:
            return 'border', f'Límite superior del rango ({rango_min}–{rango_max})'
        return 'alto', f'Por encima del rango ({rango_min}–{rango_max})'
    if rango_min is not None and abs(v - rango_min) < 1e-9:
        return 'border', f'Límite inferior del rango ({rango_min}–{rango_max})'
    if rango_max is not None and abs(v - rango_max) < 1e-9:
        return 'border', f'Límite superior del rango ({rango_min}–{rango_max})'
    return 'normal', 'Normal'


def interpret_analyte(item: dict) -> dict:
    """item: {nombre, valor, unidad?, rango?{min,max,texto}} → laboratorio case@1."""
    nombre = item.get('nombre') or item.get('name') or item.get('analyte') or ''
    valor = item.get('valor', item.get('value'))
    unidad = item.get('unidad', item.get('unit'))
    row = lookup(nombre)
    rid, loinc = (row[0], row[5]) if row else (item.get('id') or re.sub(r'\W+', '-', _norm_name(nombre))[:24], item.get('loinc'))
    rmin = rmax = rtxt = None
    if item.get('rango'):
        rmin = item['rango'].get('min')
        rmax = item['rango'].get('max')
        rtxt = item['rango'].get('texto')
    elif row:
        rmin, rmax = row[3], row[4]
        rtxt = f'{rmin}–{rmax}' + (f' {row[2]}' if row[2] else '')
    crit_lo = row[6] if row else None
    crit_hi = row[7] if row else None
    if unidad is None and row:
        unidad = row[2]
    flag, flag_text = flag_for(valor, rmin, rmax, crit_lo, crit_hi)
    nota = item.get('nota')
    if flag == 'warn' and valor in (None, ''):
        nota = nota or 'No se midió en estos laboratorios.'
    out = {
        'id': rid,
        'nombre': nombre,
        'valor': None if valor in (None, '') else (str(valor) if not isinstance(valor, str) else valor),
        'unidad': unidad,
        'rango': {'min': rmin, 'max': rmax, 'texto': rtxt} if (rmin is not None or rmax is not None or rtxt) else None,
        'loinc': loinc,
        'flag': flag,
        'fecha': item.get('fecha'),
        'documento_id': item.get('documento_id'),
        'review': empty_review(nota=nota or ('Valor leído del documento de laboratorio; confirmar contra el original.' if flag != 'normal' else None)),
    }
    if flag_text:
        out['flag_text'] = flag_text
    return out


# ---- parser de texto / CSV en español ----
# "Creatinina  0.90  mg/dL  0.70–1.20"  o CSV: nombre,valor,unidad,rango
ROW_RE = re.compile(
    r'^\s*(?P<nombre>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 /().+-]+?)\s+'
    r'(?P<valor>[-+]?\d+(?:[.,]\d+)?|Negativo|Normal|Positivo|No\s+medido)\s*'
    r'(?P<unidad>mg/dL|g/dL|mmol/L|mEq/L|10[³3]/[µu]L|%|fL|pg|U/L|ng/mL|mmHg)?\s*'
    r'(?P<rango>\d+(?:[.,]\d+)?\s*[–\-]\s*\d+(?:[.,]\d+)?)?\s*$',
    re.I
)
RANGO_RE = re.compile(r'(\d+(?:[.,]\d+)?)\s*[–\-]\s*(\d+(?:[.,]\d+)?)')


def parse_text(text: str) -> list:
    items = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or re.match(r'^(examen|analito|nombre)\b', line, re.I):
            continue
        m = ROW_RE.match(line)
        if not m:
            # try "nombre: valor unidad"
            m2 = re.match(r'^\s*([^:]+):\s*(.+)$', line)
            if not m2:
                continue
            nombre, rest = m2.group(1).strip(), m2.group(2).strip()
            parts = rest.split()
            valor = parts[0] if parts else None
            unidad = parts[1] if len(parts) > 1 else None
            item = {'nombre': nombre, 'valor': valor, 'unidad': unidad}
        else:
            item = {k: m.group(k) for k in ('nombre', 'valor', 'unidad', 'rango')}
            if item.get('rango'):
                rm = RANGO_RE.search(item['rango'])
                if rm:
                    item['rango'] = {'min': float(rm.group(1).replace(',', '.')), 'max': float(rm.group(2).replace(',', '.')), 'texto': item['rango']}
        items.append(item)
    return items


def parse_csv(text: str) -> list:
    sample = text[:200]
    dialect = csv.Sniffer().sniff(sample, delimiters=',;\t') if sample else csv.excel
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    items = []
    for r in rows:
        keys = {k.lower().strip(): k for k in r}
        def g(*names):
            for n in names:
                if n in keys:
                    return r[keys[n]]
            return None
        items.append({
            'nombre': g('nombre', 'name', 'analito', 'examen', 'prueba'),
            'valor': g('valor', 'value', 'resultado'),
            'unidad': g('unidad', 'unit', 'unidades'),
            'rango': g('rango', 'referencia', 'range'),
        })
        rng = items[-1]['rango']
        if isinstance(rng, str) and RANGO_RE.search(rng):
            rm = RANGO_RE.search(rng)
            items[-1]['rango'] = {'min': float(rm.group(1).replace(',', '.')), 'max': float(rm.group(2).replace(',', '.')), 'texto': rng}
    return items


def parse_file(path: str) -> list:
    from pathlib import Path as _P; raw = _P(path).read_text(encoding='utf-8', errors='ignore')
    if path.lower().endswith('.json'):
        data = json.loads(raw)
        if isinstance(data, dict):
            data = data.get('analytes') or data.get('laboratorios') or data.get('labs') or data.get('items') or []
        return data
    if path.lower().endswith(('.csv', '.tsv')):
        return parse_csv(raw)
    return parse_text(raw)


def interpret_list(items) -> list:
    return [interpret_analyte(it) for it in items]


# ---- reglas clínicas (misma semántica que js/ia-rules.js) ----
URGENCIA = (
    'Si hay fiebre con dolor en el costado, vómito que no para, dolor que no cede, o si el paciente deja de orinar, '
    'acudir a urgencias. Una litiasis con fiebre o con dilatación de la vía urinaria es una urgencia.'
)
PRIORIDAD = 'Prioridad para valoración ambulatoria (no es un código de urgencia por sí sola).'


def _lab(labs, *ids):
    for lab in labs or []:
        if lab.get('id') in ids or any(x in (lab.get('nombre') or '').lower() for x in ids):
            return lab
    return None


def _as_num(v):
    x = _parse_num(v)
    return x if isinstance(x, float) else None


def evaluate_rules(findings=None, laboratorios=None, flags=None, notas=None):
    findings = findings or []
    labs = laboratorios or []
    flags = flags or {}
    bag = ' '.join(notas or []).lower()
    alerts, actions = [], []
    active = [f for f in findings if (f.get('review') or {}).get('status') != 'descartada']

    def has_type(*types):
        return any(f.get('type') in types for f in active)

    litiasis = has_type('litiasis_renal', 'litiasis_ureteral', 'litiasis')
    def _hidro_txt(f):
        t = (f.get('note') or '') + ' ' + (f.get('title') or '')
        return bool(re.search(r'hidronefrosis|dilataci[oó]n de la v[ií]a', t, re.I) and not re.search(r'sin hidronefrosis|no hay hidronefrosis|sin dilataci', t, re.I))
    hidro = has_type('hidronefrosis') or any(_hidro_txt(f) for f in active)
    lito_u = has_type('litiasis_ureteral') or any(re.search(r'ur[eé]ter', f.get('location') or '', re.I) and re.search(r'lito|c[aá]lculo|litiasis', (f.get('title') or '') + (f.get('type') or ''), re.I) for f in active)
    fiebre = flags.get('fiebre') or bool(re.search(r'fiebre|febril|sepsis', bag))
    anuria = flags.get('anuria') or bool(re.search(r'anuria|retenci[oó]n urinaria|deja de orinar|no orina', bag))
    vomito = flags.get('vomito_incoercible') or bool(re.search(r'v[oó]mito incoercible|v[oó]mito que no para', bag))

    if fiebre and (lito_u or hidro or (litiasis and re.search(r'flanco|costado|fosa lumbar', bag))):
        alerts.append({'id': 'urg-urosepsis', 'level': 'urgente', 'rule': 1, 'sticky': True, 'text': URGENCIA})
    if anuria:
        alerts.append({'id': 'urg-anuria', 'level': 'urgente', 'rule': 2, 'sticky': True, 'text': URGENCIA})
    if vomito and re.search(r'lumbar|flanco|abdominal|costado', bag):
        alerts.append({'id': 'urg-vomito', 'level': 'urgente', 'rule': 3, 'sticky': True, 'text': URGENCIA})

    cr = _lab(labs, 'lab-cr', 'creatinina')
    crn = _as_num(cr.get('valor') if cr else None)
    renal_ok = cr and (cr.get('flag') == 'normal' or (crn is not None and crn <= ((cr.get('rango') or {}).get('max') or 1.2)))
    if litiasis and not (hidro or lito_u) and renal_ok:
        actions.append({'id': 'rule-4-seguimiento', 'kind': 'cuidado', 'rule': 4, 'review': empty_review(),
                        'text': 'Litiasis no obstructiva con función renal conservada: no es urgencia. Sugerir seguimiento, hidratación y estudio metabólico (el médico confirma).'})

    ph = _lab(labs, 'lab-ego-ph', 'ph urinario', 'ph')
    phn = _as_num(ph.get('valor') if ph else None)
    if litiasis and phn is not None and phn <= 5:
        actions.append({'id': 'rule-5-ph', 'kind': 'lab', 'rule': 5, 'review': empty_review(),
                        'text': 'pH urinario ≤5 + litiasis: sugerir correlación metabólica (citrato, ácido úrico); no indicar fármacos automáticos.'})

    ca = _lab(labs, 'lab-ca', 'calcio')
    calcs = [f for f in active if re.search(r'calcific', (f.get('type') or '') + (f.get('title') or ''), re.I)]
    ca_missing = (not ca) or ca.get('valor') in (None, '') or ca.get('flag') == 'warn'
    if ca_missing and len(calcs) >= 2:
        actions.append({'id': 'rule-6-calcio', 'kind': 'lab', 'rule': 6, 'review': empty_review(),
                        'text': 'Calcio sérico no medido y hay varias calcificaciones: sugerir calcio, fósforo, PTH, vitamina D y orina de 24 h.'})

    cardio = next((f for f in active if f.get('type') == 'calcificacion_cardiaca' or re.search(r'card[ií]ac', f.get('title') or '', re.I)), None)
    if cardio:
        alerts.append({'id': 'prio-cardio', 'level': 'prioridad', 'rule': 7, 'sticky': True, 'text': PRIORIDAD, 'finding': cardio.get('id')})

    ves = next((f for f in active if f.get('type') == 'vesicula' or f.get('organ') == 'vesicula'), None)
    if ves and re.search(r'sin litos|no se identifican litos|sin litos calcificados', (ves.get('note') or '') + (ves.get('title') or ''), re.I):
        actions.append({'id': 'rule-8-us-vesicula', 'kind': 'estudio', 'rule': 8, 'review': empty_review(),
                        'text': 'Vesícula sin litos calcificados en TC simple: no afirmar «sin litos»; sugerir ultrasonido si hay síntomas.'})

    for f in findings:
        blob = ' '.join([str((f.get('review') or {}).get('nota') or ''), f.get('note') or '', f.get('title') or ''])
        if (f.get('review') or {}).get('status') == 'descartada' and re.search(r'costilla|rib tip', blob, re.I):
            alerts.append({'id': 'rule-9-' + f.get('id', ''), 'level': 'info', 'rule': 9, 'sticky': False,
                           'text': f"Corrección documentada ({f.get('id')}): permanece descartada en el expediente para no reintroducirla.",
                           'finding': f.get('id')})
    return {'alerts': alerts, 'actions': actions}


def run_labs(path, findings=None, flags=None):
    items = parse_file(path)
    labs = interpret_list(items)
    ev = evaluate_rules(findings=findings, laboratorios=labs, flags=flags)
    # Hallazgos de laboratorio fuera de rango / no medidos, como propuestas
    out_findings = []
    n = 0
    for lab in labs:
        if lab['flag'] in ('alto', 'bajo', 'warn', 'border'):
            n += 1
            out_findings.append(finding(
                id=f'L{n}', type='laboratorio', title=f"{lab['nombre']}: {lab.get('valor') or 'no medido'} {lab.get('unidad') or ''}".strip(),
                organ='cuerpo', location='Laboratorio',
                note=(lab.get('flag_text') or '') + ' ' + (lab['review'].get('nota') or '') + ' Valores leídos de un documento. Confirme que coinciden con el documento original.',
                confidence_level='media', model='lab-range-engine', model_version='0.1',
                evidence=[{'type': 'laboratorio', 'id': lab['id']}],
            ))
    return {'ok': True, 'laboratorios': labs, 'findings': out_findings, **ev}

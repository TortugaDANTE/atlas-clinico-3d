"""Hallazgos compatibles con atlas-clinico/case@1 + extensión revision-clinica-1."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta

SCHEMA = 'atlas-clinico/case@1'
SCHEMA_EXTENSION = 'revision-clinica-1'
SOURCE_IA = 'interpretacion_ia'
REVIEW_STATUS = ('propuesta', 'pendiente', 'confirmada', 'descartada', 'modificada')

# Mexico City: UTC-6 (CST) / UTC-5 (CDT). Usamos el offset del sistema si es esa zona; si no, -06:00.
def now_mexico():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo('America/Mexico_City')).isoformat(timespec='seconds')
    except Exception:
        return datetime.now(timezone(timedelta(hours=-6))).isoformat(timespec='seconds')

def empty_review(status='propuesta', reviewer=None, fecha=None, nota=None):
    if status not in REVIEW_STATUS:
        raise ValueError('Estado de revisión no válido: ' + status)
    return {'status': status, 'reviewer': reviewer, 'fecha': fecha, 'nota': nota}


def finding(*, id, type, title, note, organ='cuerpo', location='', position_mm=None,
            size_mm=None, hu_max=None, source=SOURCE_IA, confidence_level='media',
            confidence_score=None, evidence=None, suggested_actions=None,
            review=None, audit=None, model=None, model_version=None, **extra):
    ev = list(evidence or [])
    if position_mm is not None and not any(e.get('type') == 'ancla_3d' for e in ev):
        ev.append({'type': 'ancla_3d', 'position_mm': list(position_mm)})
    conf = {'level': confidence_level, 'score': confidence_score}
    rev = deepcopy(review) if review else empty_review()
    item = {
        'id': id, 'type': type, 'title': title, 'organ': organ, 'location': location,
        'note': note, 'source': source, 'confidence': conf, 'evidence': ev,
        'suggested_actions': suggested_actions or [],
        'review': rev,
        'audit': audit or [{
            'fecha': now_mexico(), 'actor': model or 'pipeline',
            'de': None, 'a': rev['status'],
            'nota': f'Alta automática ({model or "pipeline"} {model_version or ""}). Preliminar hasta revisión humana.'.strip(),
        }],
    }
    if position_mm is not None:
        item['position_mm'] = list(position_mm)
    if size_mm is not None:
        item['size_mm'] = size_mm
    if hu_max is not None:
        item['hu_max'] = hu_max
    if model:
        item['model'] = {'name': model, 'version': model_version}
    item.update(extra)
    return item


def case_fragment(findings, *, case_id='local', alerts=None, actions=None, laboratorios=None, credits=None):
    out = {
        'schema': SCHEMA,
        'schema_extension': SCHEMA_EXTENSION,
        'example': True,
        'case': {
            'id': case_id,
            'disclaimer': (
                'Esta herramienta muestra una vista 3D y un expediente de apoyo. '
                'Los hallazgos marcados como *Propuesta de IA* no son un diagnóstico ni un reporte oficial de radiología. '
                'El médico tratante debe confirmar, modificar o descartar cada propuesta. '
                'No es un dispositivo médico (no tiene registro FDA ni COFEPRIS).'
            ),
        },
        'findings': findings,
    }
    if alerts or actions or laboratorios:
        out['clinical'] = {}
        if laboratorios:
            out['clinical']['laboratorios'] = laboratorios
        if alerts:
            out['clinical']['alerts'] = alerts
        if actions:
            out['clinical']['rule_actions'] = actions
    if credits:
        out['credits'] = credits
    return out

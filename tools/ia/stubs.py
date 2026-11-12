"""Ganchos claros para modelos aún no enchufados (OCR, Bio_ClinicalBERT, ECG-FM)."""
from __future__ import annotations

def _stub(adapter_id, modalities, message):
    return {
        'id': adapter_id,
        'modalities': modalities,
        'meta': {'runtime': 'stub'},
        'available': lambda: False,
        'run': lambda path, ctx: {'ok': False, 'stub': True, 'message': message, 'findings': []},
    }


def register(register_fn):
    register_fn(_stub(
        'tesseract-pdf-labs', ['LAB', 'PHOTO', 'PDF'],
        'OCR de laboratorios: enchufar Tesseract.js + PDF.js en el cliente (o Tesseract en CPU). El parser y los rangos ya corren en tools/ia/labs.py sobre texto/CSV/JSON.',
    ))
    register_fn(_stub(
        'bio-clinicalbert', ['NOTE'],
        'Bio_ClinicalBERT vía transformers.js: gancho listo. No genera diagnósticos ni reportes; solo embeddings/clasificación ligera cuando se enchufe.',
    ))
    register_fn(_stub(
        'ecg-fm', ['ECG'],
        'ECG-FM (MIT, ~91 M): gancho listo. Falta un ECG del caso y exportar los pesos a ONNX. No se corre en este prototipo.',
    ))

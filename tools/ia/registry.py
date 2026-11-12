"""Registro enchufable de modelos por modalidad. urologo puede añadir adaptadores aquí."""
from __future__ import annotations

ADAPTERS = []  # list of dicts: id, modalities, run(path, ctx)->dict, available(), meta


def register(adapter: dict):
    if not adapter.get('id'):
        raise ValueError('El adaptador necesita id')
    ADAPTERS[:] = [a for a in ADAPTERS if a['id'] != adapter['id']] + [adapter]
    return adapter


def list_adapters():
    return list(ADAPTERS)


def by_modality(modality: str):
    m = (modality or '').upper()
    return [a for a in ADAPTERS if m in [x.upper() for x in a.get('modalities', [])] and a.get('available', lambda: True)()]


def get(adapter_id: str):
    return next((a for a in ADAPTERS if a['id'] == adapter_id), None)


def register_builtins():
    from . import labs, totalseg, postprocess_hu, xray
    from . import stubs

    register({
        'id': 'lab-range-engine', 'modalities': ['LAB'],
        'meta': {'license': 'Apache-2.0 (código de la App)', 'runtime': 'cpu', 'task': 'rangos + parser ES + reglas'},
        'available': lambda: True,
        'run': lambda path, ctx: labs.run_labs(path, findings=ctx.get('findings'), flags=ctx.get('flags')),
    })
    register({
        'id': 'totalsegmentator-precompute', 'modalities': ['CT', 'MR'],
        'meta': {'license': 'Apache-2.0', 'runtime': 'precompute', 'task': 'leer máscaras / anatomy.json ya generadas'},
        'available': totalseg.available,
        'run': lambda path, ctx: totalseg.run(path, ctx),
    })
    register({
        'id': 'postprocess-hu', 'modalities': ['CT'],
        'meta': {'license': 'Apache-2.0 (código de la App)', 'runtime': 'cpu', 'task': 'UH/geometría sobre máscaras'},
        'available': postprocess_hu.available,
        'run': lambda path, ctx: postprocess_hu.run(path, ctx),
    })
    register({
        'id': 'torchxrayvision-densenet121', 'modalities': ['XR'],
        'meta': {'license': 'Apache-2.0', 'runtime': 'cpu|onnx', 'task': '18 etiquetas de radiografía de tórax'},
        'available': xray.available,
        'run': lambda path, ctx: xray.run(path, ctx),
    })
    from . import report_medgemma
    register({
        'id': 'medgemma-4b-it-informe',
        'modalities': ['REPORT', 'CT', 'LAB'],
        'meta': {
            'license': 'Health AI Developer Foundations (HAI-DEF)',
            'license_url': 'https://developers.google.com/health-ai-developer-foundations/terms',
            'runtime': 'cpu',
            'task': 'informe preliminar por paciente (labs + cortes 2D, no chat, no volumen 3D)',
            'model': 'MedGemma-4B-it Q4_K_M + mmproj-f16',
        },
        'available': report_medgemma.available,
        'run': lambda path, ctx: report_medgemma.run(path, ctx),
    })
    stubs.register(register)

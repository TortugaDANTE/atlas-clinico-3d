"""TorchXRayVision DenseNet121 (densenet121-res224-all) en CPU u ONNX.

No hay un .onnx oficial. Si existe tools/ia/fixtures/densenet121-res224-all.onnx se corre
con onnxruntime. Si hay torch+torchxrayvision, se puede exportar y/o inferir.
Si no hay ninguno, el adaptador queda disponible=False y el pipeline lo reporta claro.
Nunca envía la imagen a una API externa.
"""
from __future__ import annotations
import os
from .schema import finding

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ONNX = os.path.join(HERE, 'fixtures', 'densenet121-res224-all.onnx')
# 18 etiquetas oficiales del modelo 'all' de TorchXRayVision (Cohen et al.)
LABELS = [
    'Atelectasis', 'Consolidation', 'Infiltration', 'Pneumothorax', 'Edema',
    'Emphysema', 'Fibrosis', 'Effusion', 'Pneumonia', 'Pleural_Thickening',
    'Cardiomegaly', 'Nodule', 'Mass', 'Hernia', 'Lung Lesion', 'Fracture',
    'Lung Opacity', 'Enlarged Cardiomediastinum',
]


def _has_torch():
    try:
        import torch, torchxrayvision  # noqa: F401
        return True
    except Exception:
        return False


def _has_onnx(path=None):
    p = path or os.environ.get('XRV_ONNX') or DEFAULT_ONNX
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False
    return os.path.isfile(p)


def available():
    return _has_onnx() or _has_torch()


def export_onnx(dest=None):
    """Exporta DenseNet121 a ONNX (requiere torch y torchxrayvision)."""
    dest = dest or DEFAULT_ONNX
    import torch, torchxrayvision as xrv
    model = xrv.models.DenseNet(weights='densenet121-res224-all')
    model.eval()
    dummy = torch.zeros(1, 1, 224, 224)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    torch.onnx.export(model, dummy, dest, input_names=['image'], output_names=['logits'],
                      opset_version=17, dynamic_axes={'image': {0: 'batch'}, 'logits': {0: 'batch'}})
    return dest


def _load_image(path):
    from PIL import Image
    import numpy as np
    im = Image.open(path).convert('L').resize((224, 224))
    arr = np.asarray(im).astype('float32')
    # TorchXRayVision suele esperar escala tipo [-1024, 1024] aproximadamente
    arr = (arr / 255.0) * 2048.0 - 1024.0
    return arr[None, None, :, :]  # NCHW, 1 canal


def _sigmoid(x):
    import numpy as np
    x = np.clip(np.asarray(x, dtype='float64'), -30, 30)
    return 1.0 / (1.0 + np.exp(-x))


def infer(path, onnx_path=None):
    img = _load_image(path)
    labels = LABELS
    if _has_onnx(onnx_path):
        import onnxruntime as ort, numpy as np
        p = onnx_path or os.environ.get('XRV_ONNX') or DEFAULT_ONNX
        sess = ort.InferenceSession(p, providers=['CPUExecutionProvider'])
        name = sess.get_inputs()[0].name
        logits = sess.run(None, {name: img})[0]
        # intentar leer etiquetas del modelo torch si están
        probs = _sigmoid(logits[0])
        return list(zip(labels[:len(probs)], [float(x) for x in probs]))
    if _has_torch():
        import torch, torchxrayvision as xrv, numpy as np
        model = xrv.models.DenseNet(weights='densenet121-res224-all')
        model.eval()
        with torch.no_grad():
            out = model(torch.from_numpy(img))
            probs = torch.sigmoid(out)[0].cpu().numpy()
        labs = list(getattr(model, 'targets', labels))
        return list(zip(labs, [float(x) for x in probs]))
    raise RuntimeError('No hay ONNX ni torch+torchxrayvision para correr DenseNet121.')


def run(path, ctx=None):
    ctx = ctx or {}
    if not available():
        return {
            'ok': False, 'stub': True,
            'message': 'TorchXRayVision DenseNet121 no está listo: falta el ONNX (no hay paquete oficial; exportar con tools/ia/xray.py) o torch+torchxrayvision. No se envió la imagen a ninguna API.',
            'findings': [],
        }
    try:
        scores = infer(path, ctx.get('onnx'))
    except Exception as e:
        return {'ok': False, 'message': f'Error al inferir la radiografía: {e}', 'findings': []}
    # Umbral conservador: solo proponer etiquetas con p>=0.5; todas preliminares
    findings, n = [], 0
    for lab, p in scores:
        if p < float(ctx.get('threshold') or 0.5):
            continue
        n += 1
        findings.append(finding(
            id=f'XR{n}', type='radiografia_torax', title=f'{lab} (IA, p={p:.2f})',
            organ='cuerpo', location='Radiografía de tórax',
            note=f'Etiqueta {lab} del modelo DenseNet121-res224-all (TorchXRayVision, Apache-2.0). Probabilidad {p:.2f}. No es un diagnóstico. El médico confirma o descarta.',
            confidence_level='media' if p >= 0.7 else 'baja', confidence_score=round(p, 3),
            model='torchxrayvision-densenet121-res224-all', model_version='xrv',
        ))
    return {'ok': True, 'findings': findings, 'scores': [{'label': a, 'score': b} for a, b in scores]}

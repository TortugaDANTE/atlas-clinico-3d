"""Detección de modalidad por etiquetas DICOM, magic bytes, MIME y extensión. Sin red."""
from __future__ import annotations
import os, json
from pathlib import Path

DICOM_EXT = {'.dcm', '.dicom', '.ima'}
NIFTI_EXT = {'.nii', '.nii.gz'}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff', '.bmp'}
LAB_EXT = {'.csv', '.tsv', '.json', '.hl7', '.txt'}
ECG_EXT = {'.hea', '.dat', '.ecg', '.edf', '.wfdb'}
PDF_EXT = {'.pdf'}


def _head(path, n=512):
    with open(path, 'rb') as f:
        return f.read(n)


def _is_dicom(path, head):
    if len(head) >= 132 and head[128:132] == b'DICM':
        return True
    ext = _ext(path)
    return ext in DICOM_EXT


def _ext(path):
    p = path.lower()
    if p.endswith('.nii.gz'):
        return '.nii.gz'
    return os.path.splitext(p)[1]


def _dicom_modality(path):
    try:
        import pydicom
        ds = pydicom.dcmread(path, stop_before_pixels=True, force=True)
        return str(getattr(ds, 'Modality', '') or '').upper() or None, str(getattr(ds, 'SOPClassUID', '') or '')
    except Exception:
        return None, None


def detect(path: str) -> dict:
    """Devuelve {modality, kind, confidence, path, detail}."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    ext = _ext(path)
    head = _head(path, 512)
    name = os.path.basename(path)

    if _is_dicom(path, head):
        mod, sop = _dicom_modality(path)
        kind = 'dicom'
        # Map common DICOM modalities
        mapping = {
            'CT': 'CT', 'MR': 'MR', 'CR': 'XR', 'DX': 'XR', 'RG': 'XR',
            'US': 'US', 'ECG': 'ECG', 'ECG ': 'ECG', 'XA': 'XA', 'NM': 'OTRO',
            'PT': 'OTRO', 'PR': 'OTRO', 'SR': 'NOTE',
        }
        modality = mapping.get(mod or '', 'CT')
        return {'modality': modality, 'kind': kind, 'confidence': 'dicom-tag' if mod else 'header',
                'path': path, 'detail': {'dicom_modality': mod, 'sop': sop}}

    # NIfTI magic: 0 or 344
    def nifti(h):
        def at(o):
            return h[o:o+4] if len(h) >= o + 4 else b''
        return at(0)[:3] in (b'n+1', b'ni1') or at(344)[:3] in (b'n+1', b'ni1')

    if ext in NIFTI_EXT or nifti(head) or (ext == '.gz' and path.lower().endswith('.nii.gz')):
        return {'modality': 'CT', 'kind': 'nifti', 'confidence': 'header' if nifti(head) else 'extension',
                'path': path, 'detail': {'note': 'Volumen NIfTI; confirmar si es TC o RM.'}}

    if ext in PDF_EXT or head[:5] == b'%PDF-':
        return {'modality': 'LAB', 'kind': 'pdf', 'confidence': 'type', 'path': path,
                'detail': {'note': 'PDF: rasterizar y pasar por OCR/parser de laboratorios.'}}

    if ext == '.json' or (head.lstrip()[:1] in (b'{', b'[') and ext in LAB_EXT):
        kind = 'labs'
        try:
            data = json.loads(Path(path).read_text(encoding='utf-8'))
            if isinstance(data, dict) and (data.get('analytes') or data.get('laboratorios') or data.get('labs')):
                kind = 'labs'
            elif isinstance(data, dict) and data.get('schema', '').startswith('atlas-clinico'):
                return {'modality': 'NOTE', 'kind': 'case', 'confidence': 'json', 'path': path, 'detail': {}}
        except Exception:
            pass
        return {'modality': 'LAB', 'kind': kind, 'confidence': 'extension', 'path': path, 'detail': {}}

    if ext in {'.csv', '.tsv', '.hl7'}:
        return {'modality': 'LAB', 'kind': 'labs', 'confidence': 'extension', 'path': path, 'detail': {}}

    if ext in ECG_EXT or 'ecg' in name.lower():
        return {'modality': 'ECG', 'kind': 'ecg', 'confidence': 'extension', 'path': path, 'detail': {}}

    if ext in IMAGE_EXT:
        guess = 'XR' if any(k in name.lower() for k in ('xray', 'x-ray', 'cxr', 'chest', 'torax', 'tórax')) else 'PHOTO'
        return {'modality': guess, 'kind': 'image', 'confidence': 'type', 'path': path, 'detail': {}}

    if ext == '.txt':
        # Could be labs or notes; peek
        try:
            txt = Path(path).read_text(encoding='utf-8', errors='ignore')[:2000]
        except Exception:
            txt = ''
        if any(k in txt.lower() for k in ('creatinina', 'hemoglobina', 'mg/dl', 'mmol', 'leucocitos', 'referencia')):
            return {'modality': 'LAB', 'kind': 'labs', 'confidence': 'content', 'path': path, 'detail': {}}
        return {'modality': 'NOTE', 'kind': 'text', 'confidence': 'extension', 'path': path, 'detail': {}}

    return {'modality': 'NOTE', 'kind': 'unknown', 'confidence': 'fallback', 'path': path, 'detail': {}}

# IA médica en Atlas Clínico 3D — integración

**Estado:** prototipo local en la rama `ia-medica`. No se ha publicado ni se ha subido nada.  
**Fecha:** 12 de noviembre de 2026 (America/Mexico_City, UTC-6).  
**Base:** el visor actual (`atlas-clinico/case@1`) y, para no duplicar trabajo, `js/review.js` + `js/ai-hooks.js` ya esbozados en la rama `multipaciente`, extendidos a los cinco estados de revisión de urologo.

Este documento describe **cómo encaja** la IA en la app, qué ya corre, qué queda como gancho y cómo se enchufa la lista de modelos de urologo. No es un inventario bibliográfico: esa tabla vive en `/workspace/tomo/app_ia/propuesta_modelos_y_datos.md` (fuera del repo, con datos de trabajo).

Restricciones que se respetan:

- Solo modelos abiertos y gratuitos. Nada de APIs externas con datos de salud.
- CPU del box o el navegador (ONNX Runtime Web / transformers.js). Sin GPU de servidor.
- Cada salida de IA nace como `review.status: "propuesta"` y es **preliminar** hasta que el médico confirma, descarta, modifica o deja pendiente.
- El ejemplo extendido del caso real (`extension_case1_clinica.json`) **no se versiona**. Lleva datos del paciente; solo entra por el build cifrado privado.

---

## 1. Qué se integró

| Pieza | Dónde | Estado |
| --- | --- | --- |
| Revisión humana (5 estados, textos de urologo, historial `kind: revision`) | `js/review.js`, ganchos en `js/edit.js`, `js/store.js`, `js/main.js`, `css/ia-review.css` | **Hecho y probado en el visor** (caso de ejemplo) |
| Motor de reglas clínicas (sección 7) | `js/ia-rules.js` y `tools/ia/labs.py` | **Hecho** |
| Detección de modalidad (DICOM / NIfTI / labs / XR / ECG…) | `js/ai-hooks.js`, `tools/ia/detect.py` | **Hecho** |
| Parser de laboratorios en español + rangos de referencia + LOINC cuando se conoce | `tools/ia/labs.py` | **Hecho** (sobre JSON/CSV/TXT; OCR aún es gancho) |
| TotalSegmentator | `tools/ia/totalseg.py` | **Solo precomputo**: lee `anatomy.json` o una máscara ya generada. No corre la red. |
| Postproceso UH / geometría (cálculos en máscara, calcio aórtico ≥130 UH, UH vertebral) | `tools/ia/postprocess_hu.py` | **Hecho** (CPU, heurístico, confianza baja, siempre `propuesta`) |
| TorchXRayVision DenseNet121 | `tools/ia/xray.py` | **Gancho ejecutable**: corre si hay ONNX local o `torch+torchxrayvision`. No hay `.onnx` oficial; se puede exportar con el mismo módulo. En este box aún no están los pesos. |
| Tesseract.js + PDF.js, Bio_ClinicalBERT (transformers.js), ECG-FM | `js/ai-hooks.js`, `tools/ia/stubs.py` | **Gancho / stub** claro, sin inferencia |
| Plataforma ONNX Runtime Web + transformers.js | catalogada en `js/ai-hooks.js` (`MODEL_CATALOG`) | Lista para cuando se enchufen 3–6 |
| Modelos solo GPU (Merlin, MedSAM2, CT-FM, etc.) | sección 5 más abajo | **Fuera de alcance**; no se registran como ejecutables |
| Informe por paciente MedGemma 4B-it (GGUF Q4_K_M + mmproj, CPU, labs + cortes 2D) | `tools/ia/report_medgemma.py`, `docs/medgemma.md` | **Hecho** (local, propuesta, sin chat, sin APIs externas) |

La UI usa tal cual (o con un ajuste menor de estilo) los textos de la sección 6.4 de urologo: descargo, «Propuesta de IA — pendiente de su confirmación.», «Confianza de la IA: media. Esto no es un diagnóstico.», botones **Confirmar · Descartar · Modificar · Dejar pendiente**, toasts al confirmar/modificar, nota obligatoria al descartar, pie de laboratorios OCR y el banner de urgencia (no se oculta solo).

---

## 2. Extensión opcional de `case@1`

Se mantiene `schema: "atlas-clinico/case@1"`. Lo nuevo es opcional (`schema_extension: "revision-clinica-1"`). Un visor que ignore claves desconocidas sigue funcionando.

### Revisión (`review`)

El mismo objeto en hallazgos, `suggested_actions[]`, `review_points` y, si se desea, `organ_notes` o laboratorios:

```json
"review": { "status": "propuesta", "reviewer": null, "fecha": null, "nota": null }
```

| Estado | Quién lo pone |
| --- | --- |
| `propuesta` | El sistema, al generar la IA |
| `pendiente` | El médico la vio y la dejó para después |
| `confirmada` | El médico está de acuerdo |
| `descartada` | El médico (o una corrección documentada) la rechaza; la nota es obligatoria |
| `modificada` | El médico la acepta con cambios; el original queda en el historial / `audit` |

`source` sigue siendo `"reporte"` o `"interpretacion_ia"` (de dónde nació el dato). El juicio clínico vive en `review.status`, no se mezcla con la fuente.

Otros campos opcionales en cada hallazgo: `confidence` (`level` + `score`), `evidence[]`, `suggested_actions[]` (cada una con su propio `review`), `audit[]`.

El bloque opcional `clinical` (paciente, consentimiento, antecedentes, alergias, medicación, estudios, laboratorios con rango/LOINC/`flag`) convive con las fichas ya existentes en `clinical.documents`. No se toca `case.patient`.

**Caso de ejemplo** (`data/case-ejemplo.json`, datos ficticios): H1–H5 nacen como `propuesta`; H6 (lipoma de reporte) no fuerza revisión; **H7 queda `descartada`** (punta de una costilla flotante, con nota y `audit`), para ilustrar la regla 9 sin usar datos del paciente. El recuento del panel etiqueta por estado y muestra si el informe de IA sigue *preliminar* o ya está *revisado* (abierto = `propuesta` o `pendiente`).

**Caso real:** la corrección de H6 (calcificación de pared que era la punta de la 12.ª costilla) está en la extensión clínica privada. No se versiona en claro. Entra al sitio solo cifrada, cuando el usuario autorice un build (`tools/build_site.py` sobre `/workspace/_private_ar_medico`). Este prototipo **no** regeneró `c.bin`.

---

## 3. Cómo se usa en el visor

1. Al abrir un caso se llama `normalizeCaseReviews` (rellena `propuesta` en lo que viene de IA y no tiene estado).
2. El motor de reglas (`js/ia-rules.js`) calcula alertas y acciones a nivel de caso.
3. En **Hallazgos**, cada propuesta muestra la insignia (PRELIMINAR / PENDIENTE / CONFIRMADA / DESCARTADA / MODIFICADA), el texto de «Propuesta de IA», la confianza si hay, y los cuatro botones. Las acciones sugeridas se confirman o descartan **por separado**.
4. La decisión se guarda en el historial cifrado de siempre (`js/store.js`, `kind: "revision"`), mezclada con las ediciones de texto. `js/edit.js` ahora pliega **todas** las versiones en orden, para que una revisión no borre una edición previa (ni al revés).
5. Un hallazgo `descartada` sigue en el expediente (trazabilidad) y se atenúa o oculta en el 3D.

No hay cuentas de médico: el revisor se anota como texto libre (por omisión, «médico tratante»).

---

## 4. Pipeline local (`tools/ia/`)

```
python3 tools/ia/pipeline.py FILE [FILE...] -o out.json [--precompute anatomy.json] [--mask mask.npy] [--task kidney]
```

Flujo: archivo → detección de modalidad → primer adaptador ejecutable de esa modalidad → hallazgos `case@1` con `source: interpretacion_ia`, nombre/versión del modelo, `confidence` y `review.status: propuesta`.

Pruebas (muestras sintéticas, sin datos del paciente):

```
python3 tools/ia/test_pipeline.py
node tools/ia/test_review.mjs
# visor, caso de ejemplo (después de tools/ia/rebuild_demo_vault.py):
python3 tools/ia/test_review_ui.py
```

`rebuild_demo_vault.py` vuelve a cifrar **solo** `vault/d.bin` (el ejemplo) con la sal ya publicada. No toca el caso real.

Para añadir un modelo de la lista de urologo: registrar un adaptador en `tools/ia/registry.py` (`register({ id, modalities, available, run })`) y, si corre en el navegador, el mismo `id` en `js/ai-hooks.js` (`ModalityRegistry.register`). El pipeline y la cola (`enqueueJob`) no hace falta reescribirlos. Los pesos y el código del modelo no deben enviarse a un servicio externo.

---

## 5. Qué queda para después (GPU u otro runtime)

No caben en GitHub Pages ni en una CPU de 8 GB con una TC abdominal de 552 cortes. Se listan para no perderlos si más adelante hay hardware, **sin registrarlos como ejecutables**:

MedGemma, Merlin, MedSAM2, CT-CLIP, M3D / M3D-LaMed, Meditron-3 / OpenBioLLM / Med42, CT-FM (AIM-Harvard), OCR pesado (PaddleOCR-VL, etc.), OpenUS (ultrasonido, además CC-BY-NC, no comercial).

Cálculos renales: no hay un detector abierto tan maduro como TotalSegmentator; en este stack se usa el umbral de UH dentro de la máscara, siempre como `propuesta`.

Sybil (riesgo de cáncer de pulmón en TC de tórax de baja dosis) no encaja en esta app.

Tesseract.js + PDF.js se pueden enchufar en el cliente cuando se decidan los pesos/WASM; el parser de rangos ya está. Bio_ClinicalBERT no debe emitir diagnósticos. ECG-FM espera un ECG del caso y un ONNX.

Export FHIR R4 (apéndice de urologo): no está implementado; el visor sigue leyendo `case@1`. Habría que hacerlo en un servidor propio, no en Pages.

---

## 6. Relación con la rama `multipaciente`

Se tomaron `js/review.js` y `js/ai-hooks.js` de esa rama y se **extendieron** (de 3 a 5 estados, UI, catálogo, detección más fina). No se copió el prototipo de backend, Supabase ni el umbral de consentimiento: eso sigue en `multipaciente`. El historial de hallazgos no se duplicó: se reutiliza `js/store.js`.

---

## 7. Privacidad

- Nada de datos reales en claro en este repo. `data/case-ejemplo.json` es sintético.
- La extensión clínica del caso real permanece en `/workspace/tomo/app_ia/` (fuera de git).
- El pipeline de pruebas usa fixtures en `tools/ia/fixtures/` (laboratorios y volúmenes inventados, una imagen sintética tipo CXR).

## Informe por paciente (MedGemma 4B)

El adaptador local `medgemma-4b-it-informe` (`tools/ia/report_medgemma.py`) redacta **un informe preliminar por caso** a partir de laboratorios y cortes 2D (no chat, no volumen 3D, no envío a APIs). Licencia HAI-DEF; detalle en `docs/medgemma.md`. Si se incorpora al expediente, la ficha viaja solo en el caso real cifrado (`c.bin`), con estado `propuesta` y botones de revisión médica. Un informe solo se incluye si cada afirmación conservada es trazable a un laboratorio o a una medición/corte del caso.


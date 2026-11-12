# Informe local con MedGemma 4B (propuesta)

La app puede generar **un informe por paciente**, no un chat. Corre **en esta máquina** (CPU, llama.cpp). **No se envían** laboratorios, cortes ni textos clínicos a APIs externas.

## Licencia y atribución

- Modelo de origen: [google/medgemma-4b-it](https://huggingface.co/google/medgemma-4b-it).
- Uso sujeto a los [términos Health AI Developer Foundations (HAI-DEF)](https://developers.google.com/health-ai-developer-foundations/terms) y a la [política de usos prohibidos](https://developers.google.com/health-ai-developer-foundations/prohibited-use-policy).
- El repositorio oficial en Hugging Face está **restringido** (`gated=auto`): hay que iniciar sesión y aceptar esos términos. En esta caja se usó una cuantización GGUF comunitaria (`mradermacher/medgemma-4b-it-GGUF`, Q4_K_M + mmproj-f16), publicada con la **misma** licencia `health-ai-developer-foundations`. Los pesos **no** se versionan ni se publican con el sitio.
- Aviso exigido por HAI-DEF al redistribuir pesos (aquí no se redistribuyen; queda constancia):
  `HAI-DEF is provided under and subject to the Health AI Developer Foundations Terms of Use found at https://developers.google.com/health-ai-developer-foundations/terms`
- El informe es una **propuesta preliminar**, no un diagnóstico, no un dispositivo médico, y no sustituye al médico tratante (coherente con las restricciones de uso clínico y de práctica no autorizada de la profesión médica).

## Qué entra y qué no

- Entra: laboratorios estructurados del caso y **unos cortes 2D** (p. ej. axiales en vóxeles ya medidos).
- **No** entra el volumen 3D completo: el modelo no lo puede leer. Eso debe figurar en las limitaciones del informe.
- El médico no interroga al modelo; solo revisa la ficha (Confirmar / Descartar / Pendiente / Modificar).

## Cómo correrlo

Los binarios y los GGUF viven fuera del repo (`/workspace/_private_models/`). Salida en claro: `/workspace/_private_ar_medico/ia_informe/` (tampoco se versiona).

```sh
python3 tools/ia/report_medgemma.py --case /ruta/case.json \
  --out /workspace/_private_ar_medico/ia_informe/informe.json \
  --image corte_a.png --image corte_b.png
```

El adaptador `medgemma-4b-it-informe` está en `tools/ia/registry.py`. Si el informe se incorpora al caso real, va en `clinical.documents` del material privado y solo entra a `c.bin` en el siguiente build cifrado; el caso de ejemplo no lo lleva.

## Regla de no inventar

Un informe solo se prepara para el expediente si **cada afirmación** es trazable a un laboratorio o a un corte / medición ya registrada. Si el modelo alucina y no se puede limpiar con fiabilidad, **no** se incluye la ficha.

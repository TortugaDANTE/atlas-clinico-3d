# Atlas Clínico 3D · visor anatómico con AR (PREVIEW)

Sitio estático (sin build): `python3 -m http.server 8765` y abrir `http://127.0.0.1:8765/`. Funciona en GitHub Pages.
**Estado: previsualización con datos de ejemplo. No publicado, sin repositorio.**

## Estructura
- `index.html`, `css/`, `js/` (three.js r160 vendorizado en `vendor/`, sin CDN)
- `data/case-ejemplo.json` — caso sintético de ejemplo (esquema abajo)
- `assets/generic_abdomen.glb` — modelo genérico (nodo por órgano, mm). `assets/generic_abdomen_ar.glb` — mismo modelo en metros, sin envolturas, para Quick Look / Scene Viewer
- `js/generic-model.js` — generador procedural del modelo genérico (CC0). `tools/export_glb.py` lo exporta a GLB
- `tools/shots.py`, `tools/functest.py` — capturas y pruebas con Chromium headless

## Esquema del caso (`case.json`, schema `atlas-clinico/case@1`)
```jsonc
{
  "schema": "atlas-clinico/case@1", "example": true,
  "case": { "id", "title", "subtitle", "patient", "study", "date", "equipment", "institution",
            "general_summary", "disclaimer", "report_available": false },
  "model": {
    "units": "mm",                       // "m" se reescala a mm
    "axes": "x=izquierda del paciente, y=craneal, z=anterior",
    "transform_matrix": null,            // opcional, 16 números (column-major) para convertir ejes/origen de tus mallas
    "organs": [{
      "id": "rinon_derecho", "label": "Riñón derecho",
      "system": "oseo|urinario|vascular|digestivo|muscular|cuerpo",
      "mesh": { "file": "assets/x.glb", "node": "rinon_derecho" } | { "file": "rinon_derecho.stl" },
      "tex": "kidney", "color": "#8a3b30",          // textura procedural PBR + color base
      "explode_mm": [-125, 10, -25],               // desplazamiento a explosión 100 %
      "slice": { "gray": 0.6, "order": 30 },       // aspecto/orden en el corte 2D calculado
      "follows": "rinon_derecho",                  // (opc.) se mueve/aísla con otro órgano
      "shell": true, "opacity": 0.16, "default_visible": true, "pick": false   // (opc.) envolturas translúcidas
    }],
  },
  "findings": [{
    "id": "H1", "type": "litiasis_renal|calcificacion_extrarrenal|calcificacion_pared|lipoma|otro",
    "title", "organ": "id del órgano anfitrión", "location": "texto clínico",
    "position_mm": [x, y, z], "size_mm": 3.5 | [a, b, c], "hu_max": 980, "hu_mean": null,
    "note": "…", "source": "reporte" | "interpretacion_ia",
    "callout": { "offset_mm": [dx, dy, dz] },
    "lesion": { "kind": "lipoma", "dims_mm": [rx, ry, rz] }   // (opc.) forma 3D automática
  }],
  "organ_notes": [{ "organ", "status": "sin_hallazgos", "text" }],
  "review_points": [{ "text", "source": "reporte|interpretacion_ia" }],
  "credits": { "model": "…", "libs": ["…"] }
}
```
Carga: `?case=ruta/al/case.json` (las rutas de mallas son relativas a ese JSON). Para el caso real: copiar `modelo_abdomen_completo.glb` / STL al directorio del caso, declarar un órgano por malla (`rinon_derecho.stl`, `calculos_renales.stl`, `calcificacion_extrarrenal.stl`, `huesos.stl`…), listar hallazgos con posición (mm) y fuente; si los ejes del STL difieren, usar `model.transform_matrix`. Todo se procesa en el navegador.

## AR (sin marcadores)
- **WebXR immersive-ar + hit-test** (+ Anchors API si el navegador la ofrece): retícula, tocar para colocar, arrastrar = girar, pellizcar = escalar (la torsión con dos dedos también gira). Suelo → el modelo se coloca de pie; pared → pegado a la pared. Sin seguimiento de imágenes.
- **iOS / sin WebXR**: `<model-viewer ar ar-modes="scene-viewer quick-look">` sobre `generic_abdomen_ar.glb` (Quick Look en iPhone/iPad, Scene Viewer en Android), también sin marcadores.
- **Escritorio**: modo orbital 3D.

## Licencias
Modelo procedural propio: CC0. three.js (MIT). @google/model-viewer 3.5.0 (Apache-2.0).

## Caso real protegido (`?caso=protegido`)

El caso real (modelo 3D, hallazgos, cortes del estudio) **no está en claro en este repositorio**.
Se publica cifrado en `real/` (`c.bin` caso, `m.bin` modelo GLB, `v.bin` volumen reducido, `index.json` parámetros KDF).

- Cifrado: AES-256-GCM; clave derivada con PBKDF2-SHA256 (1 000 000 iteraciones, sal aleatoria de 16 bytes).
- Formato de archivo: `iv(12) || ciphertext+tag`, AAD = `nombre|v1`.
- Se descifra en el navegador (WebCrypto) tras la pantalla de contraseña; nada se sube a ningún servidor.
- El nombre del paciente solo existe dentro del payload cifrado.
- Los hallazgos son interpretación por IA; no hay reporte oficial de radiología.

Reconstruir (requiere el estudio en `/workspace/tomo` y `/workspace/_private_ar_medico/identity.json`, ambos fuera del repo):

    AR_MEDICO_PASSWORD='…' python3 tools/build_real.py

`AR_MEDICO_PASSWORD` debe ser una frase larga y única: quien tenga los archivos cifrados puede intentar adivinarla sin conexión.
`node tools/test_crypto_node.mjs` verifica el formato con WebCrypto de Node.

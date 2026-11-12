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

## Sitio privado con dos contraseñas

Todo el sitio (demo incluida) está cifrado en `vault/` y se publica como sitio estático (repo público `atlas-clinico-3d-web`, solo app + `vault/`).

1. **Contraseña del sitio**: PBKDF2-SHA256 (1 000 000 it., sal aleatoria) → AES-256-GCM. Sin ella no se ve nada, ni la demo.
2. **Contraseña del caso**: primer nombre + primer apellido del paciente (se normaliza: mayúsculas, sin acentos, espacios colapsados). Capa interior AES-256-GCM, solo para el caso real: `c.bin`, `m.bin`, `v.bin`.

- Formato por capa: `iv(12) || ciphertext+tag`, AAD = `nombre|v1` (sitio) / `nombre|case1` (caso).
- Se descifra en el navegador (WebCrypto); nada sale del navegador. Las claves derivadas viven solo en `sessionStorage` de la pestaña (botón «Bloquear y salir» en *Acerca de*).
- El nombre del paciente solo existe dentro del payload cifrado. No se versiona ninguna contraseña ni dato en claro.
- Los hallazgos son interpretación por IA; no hay reporte oficial de radiología.

Reconstruir (estudio en `/workspace/tomo` e identidad en `/workspace/_private_ar_medico/identity.json`, fuera del repo):

    python3 tools/build_real.py
    AR_MEDICO_PASSWORD='…' CASE_PASSWORD='PRIMER NOMBRE PRIMER APELLIDO' python3 tools/build_site.py
    tools/export_site.sh /ruta/del/repo-web      # app + vault/ cifrado + robots.txt (noindex)
    AR_MEDICO_PASSWORD='…' CASE_PASSWORD_ALT='…' python3 tools/verify_site.py https://…/   # verificación extremo a extremo

# Modelo de ejemplo de cuerpo entero

El caso genérico (`data/case-ejemplo.json`, `assets/generic_abdomen.glb`)
deja de usar el abdomen procedural de `js/generic-model.js` y pasa a un
atlas anatómico de cuerpo entero con órganos.

## Fuente y licencia

- **Fuente:** BodyParts3D 4.0, conjunto OBJ reducido al 99 %, publicado por el Database Center for Life Science (DBCLS).
- **Descarga oficial:** https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
- **Licencia oficial** (página `lic.html`, actualizada el 2025-02-27): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Atribución exigida (texto oficial, no traducir):**
  `BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International`

Esa atribución aparece en créditos de la demo (Acerca de y la ficha del caso) y en `assets/LICENSE-BodyParts3D.txt`.

## Qué se hizo

1. Se tomaron los elementos PART-OF (e ISA para el bazo) de cada órgano.
2. Se unieron, se orientaron a los ejes del visor (x = izquierda del paciente, y = craneal, z = anterior) y se centró el origen a media altura de los riñones, para que la cámara abdominal inicial siga mirando las vísceras.
3. Se decimó sin compresión Draco (el visor no carga `DRACOLoader`).
4. Tamaño: `generic_abdomen.glb` + `generic_abdomen_ar.glb` ≈ 14 MB en total (objetivo &lt; 15 MB). El GLB de AR va en metros y omite las capas cascarón (`piel`, `pared_abdominal`).
5. Las anclas de los hallazgos de ejemplo (H1–H7) se recalcularon sobre las mallas nuevas.

## Correspondencia de capas

| Id del visor | Concepto BodyParts3D |
| --- | --- |
| piel | skin |
| pared_abdominal | musculature of anterior abdominal wall |
| musculos | psoas, diafragma y musculatura corporal mayor |
| columna | vertebral column |
| costillas | rib cage |
| pelvis | bony pelvis |
| craneo | skull + mandible |
| miembros | huesos largos, manos, pies, cinturas |
| rinon_derecho / rinon_izquierdo | right / left kidney |
| ureteres, vejiga, prostata | ureters, urinary bladder, prostate |
| aorta, vena_cava | aorta, IVC + SVC |
| higado, vesicula, bazo, estomago, pancreas, colon, intestino_delgado, esofago | liver, gallbladder, spleen, stomach, pancreas, large/small intestine, esophagus |
| corazon, pulmon_derecho, pulmon_izquierdo, encefalo | heart, lungs, brain |

**Huecos del atlas de origen (no se inventó geometría):** no hay pelvis renal ni cálices (`colector_*` omitidos) ni malla de grasa visceral (`grasa_visceral` omitida).

## Cómo regenerar

Los OBJ oficiales no se versionan (pesan cientos de MB). Con el archivo oficial descomprimido en `/workspace/_private_bp3d`:

```sh
python3 tools/modelo/build_generic_body.py
# actualiza data/case-ejemplo.json a mano o reutilizando tools/modelo/anchors.json
python3 tools/ia/rebuild_demo_vault.py   # re-cifra solo d.bin, g.bin y ga.bin
```

El caso real (TC del paciente, `c.bin` / `m.bin`) no se toca.

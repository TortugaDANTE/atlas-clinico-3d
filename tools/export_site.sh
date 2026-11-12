#!/bin/sh
# Genera la carpeta pública (solo app + vault cifrado). Uso: tools/export_site.sh /ruta/destino
set -e; ROOT=$(cd "$(dirname "$0")/.." && pwd); D=${1:?destino}
mkdir -p "$D"; find "$D" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cd "$ROOT"; cp -r index.html css js vendor vault "$D"/
printf 'User-agent: *\nDisallow: /\n' > "$D/robots.txt"; touch "$D/.nojekyll"

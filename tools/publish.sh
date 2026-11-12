#!/bin/sh
# Publica: reconstruye la bóveda cifrada con las contraseñas REALES (entorno), la copia al repo público y hace push a ambos repos.
# Requiere AR_MEDICO_PASSWORD y CASE_PASSWORD en el entorno (no se imprimen). Uso: tools/publish.sh "mensaje"
set -e; ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
: "${AR_MEDICO_PASSWORD:?falta AR_MEDICO_PASSWORD}"; : "${CASE_PASSWORD:?falta CASE_PASSWORD}"
python3 tools/build_site.py && tools/export_site.sh /workspace/_site
G="-c user.name=TortugaDANTE -c user.email=noreply@users.noreply.github.com"
git add -A && git $G commit -qm "${1:-Actualización 3}" || true;  git push -q origin HEAD:main
(cd /workspace/_site && git add -A && git $G commit -qm "${1:-Actualización 3} (build cifrado)" && git push -q origin HEAD:main)
echo publicado

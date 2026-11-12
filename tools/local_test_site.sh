#!/bin/sh
# Sitio de PRUEBA local: app actual + bóveda de prueba (contraseña de prueba descartable). Uso: tools/local_test_site.sh /ruta/destino /ruta/vault_de_prueba
set -e; ROOT=$(cd "$(dirname "$0")/.." && pwd); "$ROOT/tools/export_site.sh" "$1"; rm -rf "$1/vault"; cp -r "$2" "$1/vault"

#!/usr/bin/env python3
"""Re-cifra SOLO el caso de ejemplo (d.bin) y sus mallas (g.bin, ga.bin) con la sal ya publicada en vault/index.json.

No toca c.bin ni el resto del caso real. Requiere AR_MEDICO_PASSWORD (nunca se imprime).
Uso: python3 tools/ia/rebuild_demo_vault.py
"""
import os, sys, json, hashlib, secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get('VAULT_OUT') or os.path.join(ROOT, 'vault')
pw = os.environ.get('AR_MEDICO_PASSWORD')
if not pw:
    print('FALTA AR_MEDICO_PASSWORD'); sys.exit(2)
pw = unicodedata.normalize('NFC', pw).strip()
idx = json.load(open(os.path.join(OUT, 'index.json')))
salt = bytes.fromhex(idx['salt'])
key = hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), salt, idx['iterations'], 32)
del pw
aes = AESGCM(key)
demo = json.load(open(os.path.join(ROOT, 'data/case-ejemplo.json')))
demo['assets'] = {'assets/generic_abdomen.glb': 'g.bin'}
data = json.dumps(demo, ensure_ascii=False).encode()
def enc_demo(name, payload):
    iv = secrets.token_bytes(12)
    open(os.path.join(OUT, name), 'wb').write(iv + aes.encrypt(iv, payload, name.encode() + idx['aad_suffix'].encode()))

enc_demo('d.bin', data)
enc_demo('g.bin', open(os.path.join(ROOT, 'assets/generic_abdomen.glb'), 'rb').read())
enc_demo('ga.bin', open(os.path.join(ROOT, 'assets/generic_abdomen_ar.glb'), 'rb').read())
print('d.bin, g.bin y ga.bin actualizados (solo el caso de ejemplo). index.json y el caso real no se tocaron.')

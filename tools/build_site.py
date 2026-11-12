#!/usr/bin/env python3
"""Cifra TODO el contenido del sitio (caso real + caso de ejemplo) en vault/ con una sola contraseña.
Requiere en el entorno (nunca se imprimen): AR_MEDICO_PASSWORD (sitio) y CASE_PASSWORD (caso real: primer nombre + primer apellido del paciente;
se normaliza: mayúsculas, sin acentos, espacios colapsados). Capas: sitio (todo) y caso (interior, solo los archivos del caso real). AES-256-GCM, clave PBKDF2-SHA256 (1 000 000 it., sal aleatoria).
Entradas: /workspace/_private_ar_medico/{case.json,model.glb,volume.bin.gz} (fuera del repo) + data/ y assets/ de la demo.
Salida  : vault/{index.json,k.bin,d.bin,g.bin,ga.bin,ck.bin,c.bin,m.bin,v.bin}"""
import os, sys, json, hashlib, secrets, unicodedata, re
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PRIV = '/workspace/_private_ar_medico'; OUT = f'{ROOT}/vault'; ITER = 1_000_000
pw = os.environ.get('AR_MEDICO_PASSWORD'); cpw = os.environ.get('CASE_PASSWORD')
if not pw or not cpw: print('FALTA AR_MEDICO_PASSWORD o CASE_PASSWORD'); sys.exit(2)
norm = lambda x: re.sub(r'\s+', ' ', ''.join(c for c in unicodedata.normalize('NFD', x) if not unicodedata.combining(c)).upper()).strip()
pw = unicodedata.normalize('NFC', pw).strip()  # igual que el navegador: NFC + sin espacios al inicio/fin (sigue distinguiendo mayúsculas)
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT): os.remove(f'{OUT}/{f}')
salt = secrets.token_bytes(16); key = hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), salt, ITER, 32); del pw
aes = AESGCM(key)
csalt = secrets.token_bytes(16); ckey = hashlib.pbkdf2_hmac('sha256', norm(cpw).encode('utf-8'), csalt, ITER, 32); del cpw
caes = AESGCM(ckey); CASE_FILES = {'c.bin', 'm.bin', 'v.bin', 'ck.bin'}  # + imágenes (i1.bin…) según los documentos clínicos
def enc(name, data):
    if name in CASE_FILES:  # capa interior (llave del caso)
        iv = secrets.token_bytes(12); data = iv + caes.encrypt(iv, data, name.encode() + b'|case1')
    iv = secrets.token_bytes(12); open(f'{OUT}/{name}', 'wb').write(iv + aes.encrypt(iv, data, name.encode() + b'|v1'))
rd = lambda p: open(p, 'rb').read()
IMGS = {}
demo = json.load(open(f'{ROOT}/data/case-ejemplo.json')); demo['assets'] = {'assets/generic_abdomen.glb': 'g.bin'}
enc('k.bin', b'atlas-clinico-3d:ok')
enc('d.bin', json.dumps(demo, ensure_ascii=False).encode()); enc('g.bin', rd(f'{ROOT}/assets/generic_abdomen.glb')); enc('ga.bin', rd(f'{ROOT}/assets/generic_abdomen_ar.glb'))
case = json.load(open(f'{PRIV}/case.json'))
# Datos de identidad (paciente, edad, institución): privados, solo dentro del payload cifrado
if os.path.exists(f'{PRIV}/identity.json'): case['case'].update(json.load(open(f'{PRIV}/identity.json')))
# Documentos clínicos opcionales (laboratorio, impresión…): viven solo en la carpeta privada y entran únicamente al payload cifrado
if os.path.exists(f'{PRIV}/clinical.json'):
    cl = json.load(open(f'{PRIV}/clinical.json')); case['clinical'] = cl['clinical']
    drop = cl.get('review_points_drop_containing')
    case['review_points'] = [p for p in case.get('review_points', []) if not (drop and drop in p['text'])] + cl.get('review_points_add', [])
    # imágenes de las fichas: se cifran como archivos del caso (i1.bin…); el payload solo guarda nombre lógico -> archivo cifrado (sin rutas locales)
    n_img = 0; case.setdefault('assets', {})
    for d_ in case['clinical']['documents']:
        for im in d_.get('images', []):
            n_img += 1; name = f'i{n_img}.bin'; CASE_FILES.add(name); case['assets'][im['file']] = name; IMGS[name] = open(im.pop('src'), 'rb').read()
for nm, data in IMGS.items(): enc(nm, data)
enc('ck.bin', b'atlas-clinico-3d:case-ok'); enc('c.bin', json.dumps(case, ensure_ascii=False).encode()); enc('m.bin', rd(f'{PRIV}/model.glb')); enc('v.bin', rd(f'{PRIV}/volume.bin.gz'))
json.dump({'v': 2, 'ver': secrets.token_hex(6), 'cipher': 'AES-256-GCM', 'kdf': 'PBKDF2-SHA256', 'iterations': ITER, 'salt': salt.hex(), 'check': 'k.bin', 'aad_suffix': '|v1',
           'cases': {'c.bin': {'salt': csalt.hex(), 'iterations': ITER, 'check': 'ck.bin', 'files': sorted(CASE_FILES), 'aad_suffix': '|case1'}}}, open(f'{OUT}/index.json', 'w'))
print('vault OK:', sorted(os.listdir(OUT)))

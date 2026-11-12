#!/usr/bin/env python3
"""Cifra TODO el contenido del sitio (caso real + caso de ejemplo) en vault/ con una sola contraseña.
Requiere en el entorno (nunca se imprimen): AR_MEDICO_PASSWORD (sitio) y CASE_PASSWORD (caso real: primer nombre + primer apellido del paciente;
se normaliza: mayúsculas, sin acentos, espacios colapsados). Capas: sitio (todo) y caso (interior, solo los archivos del caso real). AES-256-GCM, clave PBKDF2-SHA256 (1 000 000 it., sal aleatoria).
Entradas: /workspace/_private_ar_medico/{case.json,model.glb,volume.bin.gz} (fuera del repo) + data/ y assets/ de la demo.
Salida  : vault/{index.json,k.bin,d.bin,g.bin,ga.bin,ck.bin,c.bin,m.bin,v.bin}"""
import os, sys, json, hashlib, secrets, unicodedata, re
import trimesh
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PRIV = '/workspace/_private_ar_medico'; OUT = os.environ.get('VAULT_OUT') or f'{ROOT}/vault'; ITER = 1_000_000
pw = os.environ.get('AR_MEDICO_PASSWORD'); cpw = os.environ.get('CASE_PASSWORD')
if not pw or not cpw: print('FALTA AR_MEDICO_PASSWORD o CASE_PASSWORD'); sys.exit(2)
norm = lambda x: re.sub(r'\s+', ' ', ''.join(c for c in unicodedata.normalize('NFD', x) if not unicodedata.combining(c)).upper()).strip()
pw = unicodedata.normalize('NFC', pw).strip()  # igual que el navegador: NFC + sin espacios al inicio/fin (sigue distinguiendo mayúsculas)
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT): os.remove(f'{OUT}/{f}')
# Acceso multiusuario: llave maestra aleatoria (cifra todo); cada usuario tiene su envoltura PBKDF2(USUARIO\0contraseña, sal propia, 1 M it.) -> AES-GCM(llave maestra).
# Usuarios adicionales: JSON {"USUARIO": "contraseña"} en EXTRA_USERS_FILE (por defecto /workspace/_private_ar_medico/extra_users.json, FUERA del repo, modo 600). Nunca se imprimen ni se versionan.
def _mkwrap(u_, p_):
    us = secrets.token_bytes(16); kek = hashlib.pbkdf2_hmac('sha256', (u_ + '\0' + p_).encode('utf-8'), us, ITER, 32); iv_ = secrets.token_bytes(12)
    return {'salt': us.hex(), 'iterations': ITER, 'wrap': (iv_ + AESGCM(kek).encrypt(iv_, key, b'master|wrap1')).hex()}
USERS = {'ADMIN': pw}; _xf = os.environ.get('EXTRA_USERS_FILE', f'{PRIV}/extra_users.json')
if os.path.exists(_xf):
    assert (os.stat(_xf).st_mode & 0o077) == 0, 'EXTRA_USERS_FILE debe ser modo 600'
    for u_, p_ in json.load(open(_xf)).items():
        u_ = unicodedata.normalize('NFC', u_).strip().upper(); assert u_ and u_ not in USERS, 'usuario vacío o repetido'; USERS[u_] = unicodedata.normalize('NFC', p_).strip()
key = secrets.token_bytes(32); WRAPS = [_mkwrap(u_, p_) for u_, p_ in USERS.items()]; del pw, USERS
secrets.SystemRandom().shuffle(WRAPS)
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
# extensión clínica privada del urólogo (revisión por estados; H6 descartada): solo entra por este build cifrado
import apply_extension as _ax
_bones = trimesh.load('/workspace/tomo/modelo3d/huesos.stl') if os.path.exists('/workspace/tomo/modelo3d/huesos.stl') else None
def _vox2app(z, r, c):
    SPX = 0.86706640625; cx = float((_bones.bounds[0][0] + _bones.bounds[1][0]) / 2); cy = float((_bones.bounds[0][1] + _bones.bounds[1][1]) / 2)
    return [round(c * SPX - cx, 2), round(z - 275.0, 2), round(-r * SPX - cy, 2)]
EXT_REPORT = _ax.apply(case, _vox2app if _bones is not None else None); print('extensión clínica:', {k: v for k, v in EXT_REPORT.items()})
# anatomía completa aproximada (tools/build_anatomy.py): un GLB comprimido por sistema, cifrado dentro del caso (ambas capas)
AN = f'{PRIV}/anatomy/anatomy.json'
if os.path.exists(AN):
    an = json.load(open(AN)); RES = '1.5 mm' if 'full' in an.get('segmentation', '') else '3 mm'; have = {o['id'] for o in case['model']['organs']}
    for o in an['organs']:
        if o['id'] not in have: case['model']['organs'].append(o)
    for k, (sysname, fn) in enumerate(sorted(an['files'].items()), 1):
        nm = f'a{k}.bin'; CASE_FILES.add(nm); case['assets'][fn] = nm; IMGS[nm] = open(f'{PRIV}/anatomy/{fn}', 'rb').read()
    case['limitations'] = [t for t in case['limitations'] if not t.startswith('Modelo 3D: solo se segmentaron')] + [
        f"Anatomía completa del modelo 3D: segmentación AUTOMÁTICA y APROXIMADA ({len(an['organs'])} estructuras, TotalSegmentator, resolución de {RES}); los contornos no son una medición ni un diagnóstico. Grasa subcutánea y visceral estimadas solo por densidad (−190 a −30 UH) y posición. Pulmones y corazón solo hasta donde llega el campo del estudio.",
        'Los riñones, la vesícula, los focos densos y el esqueleto completo conservan sus mallas propias del estudio; las demás estructuras vienen de la segmentación automática.']
    case['credits']['libs'] = case['credits'].get('libs', []) + ['TotalSegmentator (Wasserthal et al., Apache-2.0) para la segmentación automática; resultados aproximados']
    RJ = f'{PRIV}/anatomy/reading.json'   # lectura órgano por órgano (urólogo, IA) adjunta a cada capa 3D
    if os.path.exists(RJ):
        items = json.load(open(RJ))['items']
        # vía urinaria (urólogo): los uréteres pasan a «parcialmente observados»; pelvis renal y vesículas seminales con su nueva nota; lecturas ya enlazadas a las nuevas capas
        for e in items:
            o_ = e['organo']
            if o_.startswith('Uréteres'):
                e['estado'] = 'parcial'; e['capas'] = ['ureter_der', 'ureter_izq']; e['confianza'] = 'alta en el tramo observado; baja en el resto'
                e['nota'] = ('Parcialmente observados: derecho cortes 357→323 e izquierdo 350→323 (calibre ≈ 4–4.5 mm, ≈ 22–26 UH, no dilatados; confianza alta en el tramo medio). '
                             'Entre los cortes ≈ 322 y 143 y en la unión ureterovesical el uréter NO se ve (se aplana contra el psoas y la cava y se pierde entre los vasos pélvicos): ese tramo no se dibuja ni se aproxima, '
                             'y allí no se descartó por completo un lito de baja densidad. Tampoco se ve la uretra en esta TC (no se dibuja). Si hay síntomas: ultrasonido renal/vesical y/o TC con protocolo de litiasis.')
            elif 'pelvis renal derecha' in o_: e['capas'] = ['pelvis_renal_der', 'rinon_derecho']; e['confianza'] = 'media-baja'
            elif 'pelvis renal izquierda' in o_: e['capas'] = ['pelvis_renal_izq', 'rinon_izquierdo']; e['confianza'] = 'media-baja'
            elif o_.startswith('Vesículas seminales'): e['nota'] = (e.get('nota') or '') + ' Nota: la máscara automática de la próstata puede incluir el borde de las vesículas seminales (cortes 134–140); no se dibujan como estructura propia.'
            elif o_.startswith('Vejiga'): e['confianza'] = 'alta'
            elif o_.startswith('Próstata'): e['confianza'] = 'media-alta'
        keep = ['organo', 'estado', 'estado_texto', 'confianza', 'cortes', 'punto', 'punto_mm', 'tamano', 'uh_media', 'uh_desv', 'uh_fuente', 'nota']
        slim = lambda e: {**{k: e.get(k) for k in keep}, 'verif': {'dentro': e['comprobacion'].get('dentro_de_segmentacion'), 'dist_mm': e['comprobacion'].get('distancia_mm_a_segmentacion'), 'hu': e['comprobacion'].get('hu_en_punto')}}
        byorg = {}
        for e in items:
            for oid in e['capas']: byorg.setdefault(oid, []).append(slim(e))
        for o in case['model']['organs']:
            if o['id'] in byorg: o['reading'] = byorg[o['id']]
        case['reading_unmapped'] = [slim(e) for e in items if not any(c in {o['id'] for o in case['model']['organs']} for c in e['capas'])]
        FR = {'H1': 'Cálculo renal derecho #1', 'H2': 'Cálculo renal derecho #2', 'H3': 'Cálculo renal derecho #3', 'H4': 'Cálculo renal izquierdo', 'H5': 'Mesenterio', 'H6': 'Pared abdominal – punta de costilla', 'H7': 'Vesícula biliar', 'H8': 'Calcificación cardiaca', 'H9': 'Foco cálcico'}
        for f_ in case['findings']:   # cada hallazgo enlaza a su lectura órgano por órgano (misma fuente: urólogo, IA)
            pre = FR.get(f_['id']); rr = [slim(e) for e in items if pre and e['organo'].startswith(pre)]
            if rr: f_['reading'] = rr
        case['organ_notes'] = [{'organ': (e['capas'] or [''])[0], 'label': e['organo'], 'status': 'sin_hallazgos', 'text': (e.get('nota') or '')[:230] + ('…' if len(e.get('nota') or '') > 230 else '')} for e in items if e['estado'] in ('normal', 'variante')]
    case['safety_alert'] = 'Si hay fiebre, dolor intenso de costado, sangre en la orina o no puede orinar, acuda a urgencias.'
    case['anatomy'] = {'segmentation': f'TotalSegmentator (modelo total, {RES})', 'structures': len(an['organs']), 'checks': an.get('checks'), 'fat_ml': an.get('fat_ml')}
for nm, data in IMGS.items(): enc(nm, data)
enc('ck.bin', b'atlas-clinico-3d:case-ok'); enc('c.bin', json.dumps(case, ensure_ascii=False).encode()); enc('m.bin', rd(f'{PRIV}/model.glb')); enc('v.bin', rd(f'{PRIV}/volume.bin.gz'))
json.dump({'v': 3, 'ver': secrets.token_hex(6), 'cipher': 'AES-256-GCM', 'kdf': 'PBKDF2-SHA256', 'iterations': ITER, 'users': WRAPS, 'check': 'k.bin', 'aad_suffix': '|v1',
           'cases': {'c.bin': {'salt': csalt.hex(), 'iterations': ITER, 'check': 'ck.bin', 'files': sorted(CASE_FILES), 'aad_suffix': '|case1'}}}, open(f'{OUT}/index.json', 'w'))
print('vault OK:', sorted(os.listdir(OUT)))

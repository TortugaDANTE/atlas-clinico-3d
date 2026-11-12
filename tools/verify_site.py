"""Verifica un sitio publicado/local. Uso: AR_MEDICO_PASSWORD=... CASE_PASSWORD_ALT=... python3 tools/verify_site.py URL_BASE (acaba en /)"""
import os, re, sys, urllib.request, json
from playwright.sync_api import sync_playwright
B = sys.argv[1]; pw = os.environ['AR_MEDICO_PASSWORD']; cpw = os.environ['CASE_PASSWORD_ALT']  # variante con minúsculas/acentos para probar la normalización
def get(p): return urllib.request.urlopen(urllib.request.Request(B + p, headers={'User-Agent': 'verify'})).read()
idx = json.loads(get('vault/index.json')); print('index:', {k: v for k, v in idx.items() if k != 'salt'})
bad = []
for f in ['k.bin', 'ck.bin', 'd.bin', 'g.bin', 'ga.bin', 'c.bin', 'm.bin', 'v.bin', 'i1.bin', 'i2.bin', 'i3.bin', 'i4.bin', 'i5.bin']:
    d = get('vault/' + f)
    if re.search(rb'glTF|"findings"|"position_mm"|"patient"|"organs"|"schema"|generic_abdomen', d[:20000]): bad.append(f)
print('vault/*.bin con texto/estructura legible:', bad or 'ninguno', '| bytes c.bin', len(get('vault/c.bin')))
for f in ['data/case-ejemplo.json', 'assets/generic_abdomen.glb', 'real/c.bin']:
    try: get(f); print('ATENCION: accesible en claro', f)
    except Exception as e: print('no existe (ok):', f, str(e)[:20])
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox', '--ignore-gpu-blocklist'])
    dev = os.environ.get('VERIFY_DEVICE')  # p.ej. 'iPhone 13' o 'Pixel 7'
    ctx = b.new_context(**p.devices[dev]) if dev else b.new_context(viewport={'width': 1280, 'height': 800})
    if dev: print('dispositivo emulado:', dev, p.devices[dev]['user_agent'][:60], p.devices[dev]['viewport'])
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append('console:' + m.text) if m.type == 'error' else None)
    pg.goto(B); pg.wait_for_timeout(2500)
    print('pantalla de contraseña visible:', pg.is_visible('#gate'), '| UI oculta:', not pg.is_visible('#topbar'), '| demo cargada sin clave:', pg.evaluate('!!window.__ready'))
    inp = pg.locator('#gatePw'); inp.fill('clave-incorrecta-123'); inp.press('Enter'); pg.wait_for_timeout(9000)
    print('clave incorrecta ->', pg.inner_text('#gateMsg'), '| ready:', pg.evaluate('!!window.__ready'))
    at = pg.evaluate("['autocapitalize','autocorrect','spellcheck','autocomplete'].map(a=>a+'='+document.querySelector('#gatePw').getAttribute(a)).join(' ')"); print('atributos del campo:', at)
    inp.fill(pw + '  '); inp.press('Enter'); pg.wait_for_function('window.__ready===true', timeout=90000)   # con espacios al final (teclado móvil)
    print('demo abierta (clave con espacios finales):', pg.inner_text('#caseChipText')[:60], '| gate oculto:', not pg.is_visible('#gate'))
    print('demo: pestaña Clínicos visible (debe ser False):', pg.is_visible('#tabClinic'))
    pg.screenshot(path='/workspace/ar-medico/previews/site_demo_tras_clave.png')
    pg.click('#btnLock'); pg.wait_for_selector('#gateTitle:has-text("Caso protegido")', timeout=30000); pg.wait_for_timeout(500)
    print('pide contraseña del caso:', pg.is_visible('#gate'), '| ready:', pg.evaluate('!!window.__ready'))
    pg.screenshot(path='/workspace/ar-medico/previews/site_contrasena_caso.png')
    inp = pg.locator('#gatePw')
    inp.fill(pw); inp.press('Enter'); pg.wait_for_timeout(9000)   # la clave del sitio NO abre el caso
    print('clave del sitio como clave de caso ->', pg.inner_text('#gateMsg'))
    inp.fill('PEDRO LOPEZ'); inp.press('Enter'); pg.wait_for_timeout(9000)
    print('clave de caso incorrecta ->', pg.inner_text('#gateMsg'), '| ready:', pg.evaluate('!!window.__ready'))
    inp.fill(cpw); inp.press('Enter'); pg.wait_for_function('window.__ready===true', timeout=120000); pg.wait_for_timeout(3000)
    print('caso real abierto:', pg.inner_text('#caseChipText')[:70], '| gate visible:', pg.is_visible('#gate'))
    print('real: pestaña Clínicos visible:', pg.is_visible('#tabClinic'), '| botón Clínicos en toolbar:', pg.is_visible('#btnClinic'))
    pg.click('#mnClinic' if dev else '#btnClinic'); pg.wait_for_timeout(800); print('fichas clínicas:', pg.locator('#tab-clinic .ficha').count())
    pg.screenshot(path='/workspace/ar-medico/previews/site_real_tras_clave.png')
    pg.click('#btnLock'); pg.wait_for_function('window.__ready===true', timeout=90000); pg.wait_for_timeout(1500)
    pg.click('#btnLock'); pg.wait_for_function('window.__ready===true', timeout=90000); pg.wait_for_timeout(3000)
    print('ida y vuelta demo<->real sin repetir claves, gate visible:', pg.is_visible('#gate'), '|', pg.inner_text('#caseChipText')[:40])
    pg2 = ctx.new_page(); pg2.goto(B + '?caso=protegido'); pg2.wait_for_timeout(2500); print('pestaña nueva (sin sesión) pide clave del sitio:', pg2.is_visible('#gate'), pg2.inner_text('#gateTitle'), '| ready:', pg2.evaluate('!!window.__ready'))
    print('errores:', errs or 'ninguno')

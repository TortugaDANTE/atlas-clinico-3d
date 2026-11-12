"""Capturas del panel Clínicos (sitio cifrado). AR_MEDICO_PASSWORD y CASE_PASSWORD por entorno. Uso: python3 tools/shots_clinic.py URL_BASE [phone]"""
import os, sys
from playwright.sync_api import sync_playwright
B = sys.argv[1]; phone = len(sys.argv) > 2; pw = os.environ['AR_MEDICO_PASSWORD']; cpw = os.environ['CASE_PASSWORD']
OUT = '/workspace/ar-medico/previews/real_'
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox', '--ignore-gpu-blocklist'])
    ctx = b.new_context(viewport={'width': 390, 'height': 800} if phone else {'width': 1280, 'height': 800}, device_scale_factor=2 if phone else 1, is_mobile=phone, has_touch=phone)
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.goto(B + '?caso=protegido&nohero'); pg.wait_for_selector('#gatePw'); pg.fill('#gatePw', pw); pg.press('#gatePw', 'Enter')
    pg.wait_for_selector('#gateTitle:has-text("Caso protegido")', timeout=60000); pg.fill('#gatePw', cpw); pg.press('#gatePw', 'Enter')
    pg.wait_for_function('window.__ready===true', timeout=120000); pg.wait_for_timeout(2500)
    suf = 'phone' if phone else 'desktop'
    if phone: pg.click('#mnClinic')
    else: pg.click('#btnClinic')
    pg.wait_for_timeout(1500); pg.screenshot(path=f'{OUT}5_clinicos_fichas_{suf}.png')
    pg.click('#tab-clinic [data-kid]'); pg.wait_for_timeout(2500); pg.screenshot(path=f'{OUT}5b_clinicos_riñones_laboratorio_3d_{suf}.png')
    pg.evaluate("document.querySelector('#tab-clinic').scrollTop=620"); pg.wait_for_timeout(500); pg.screenshot(path=f'{OUT}5c_clinicos_fichas_lab_{suf}.png')
    pg.evaluate("const d=document.querySelectorAll('#tab-clinic details.full')[1]; d.open=true; d.scrollIntoView()"); pg.wait_for_timeout(500); pg.screenshot(path=f'{OUT}5d_clinicos_documento_md_{suf}.png')
    if not phone:
        with pg.expect_download() as dl: pg.click('#tab-clinic [data-dl="lab-ego"]')
        d = dl.value; d.save_as('/tmp/dl.md'); print('descarga:', d.suggested_filename, os.path.getsize('/tmp/dl.md'), 'bytes')
        pg.evaluate("window.print=()=>{}"); pg.click('#tab-clinic [data-print]'); pg.wait_for_timeout(800); pg.emulate_media(media='print')
        pg.pdf(path='/workspace/ar-medico/previews/real_6_fichas_imprimir_desktop.pdf', format='A4', print_background=True); print('pdf ok')
    print('errores:', errs or 'ninguno')

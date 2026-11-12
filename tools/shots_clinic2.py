"""Capturas actualización 2 (cardíaco, vesícula, columna). AR_MEDICO_PASSWORD y CASE_PASSWORD por entorno. Uso: python3 tools/shots_clinic2.py URL_BASE [phone]"""
import os, sys
from playwright.sync_api import sync_playwright
B = sys.argv[1]; phone = len(sys.argv) > 2; pw = os.environ['AR_MEDICO_PASSWORD']; cpw = os.environ['CASE_PASSWORD']
OUT = '/workspace/ar-medico/previews/real_'; suf = 'phone' if phone else 'desktop'
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox', '--ignore-gpu-blocklist'])
    ctx = b.new_context(viewport={'width': 390, 'height': 800} if phone else {'width': 1280, 'height': 800}, device_scale_factor=2 if phone else 1, is_mobile=phone, has_touch=phone)
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.goto(B + '?caso=protegido&nohero'); pg.wait_for_selector('#gatePw'); pg.fill('#gatePw', pw); pg.press('#gatePw', 'Enter')
    pg.wait_for_selector('#gateTitle:has-text("Caso protegido")', timeout=60000); pg.fill('#gatePw', cpw); pg.press('#gatePw', 'Enter')
    pg.wait_for_function('window.__ready===true', timeout=120000); pg.wait_for_timeout(2500)
    print('hallazgos 3D:', pg.evaluate('viewer?.findings?.length ?? window.viewer?.findings?.length'))
    pg.click('#mnClinic' if phone else '#btnClinic'); pg.wait_for_timeout(2500)
    pg.screenshot(path=f'{OUT}7_clinicos_cardiaco_prioridad_{suf}.png')
    pg.evaluate("document.querySelectorAll('#tab-clinic img[data-img]').forEach(i=>i.loading='eager')"); pg.wait_for_timeout(2500)
    print('fichas:', pg.locator('#tab-clinic .ficha').count(), '| imágenes descifradas:', pg.evaluate("[...document.querySelectorAll('#tab-clinic img[data-img]')].filter(i=>i.naturalWidth>0).length"), '/', pg.locator('#tab-clinic img[data-img]').count())
    pg.click('#tab-clinic [data-fly="H8"]'); pg.wait_for_timeout(2500); pg.screenshot(path=f'{OUT}7b_corazon_3d_{suf}.png')
    pg.click('#tab-clinic [data-fly="H7"]') if not phone else None
    if not phone:
        pg.wait_for_timeout(2500); pg.screenshot(path=f'{OUT}7c_vesicula_3d_{suf}.png')
        pg.evaluate("document.querySelector('#tab-clinic [data-doc=columna]').scrollIntoView()"); pg.wait_for_timeout(400); pg.screenshot(path=f'{OUT}7d_columna_ficha_{suf}.png')
        pg.evaluate("document.querySelector('#tab-clinic [data-doc=columna] .chart').scrollIntoView()"); pg.wait_for_timeout(300); pg.screenshot(path=f'{OUT}7g_columna_grafica_{suf}.png')
        pg.click('#tab-clinic [data-overlay="spine"]'); pg.wait_for_timeout(2500); pg.screenshot(path=f'{OUT}7e_columna_niveles_3d_{suf}.png')
        pg.evaluate("document.querySelector('#tab-clinic [data-doc=vesicula]').scrollIntoView()"); pg.wait_for_timeout(400); pg.screenshot(path=f'{OUT}7f_vesicula_ficha_{suf}.png')
    print('errores:', errs or 'ninguno')

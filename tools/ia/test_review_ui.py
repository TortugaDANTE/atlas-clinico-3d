#!/usr/bin/env python3
"""Prueba headless de la UI de revisión (caso de EJEMPLO). Sin caso real.
Uso: AR_MEDICO_PASSWORD=… python3 tools/ia/test_review_ui.py [URL]
Si no hay URL, se sirve el árbol local (necesita d.bin ya re-cifrado).
"""
import os, sys, time, json, threading, http.server, socketserver
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
B = sys.argv[1] if len(sys.argv) > 1 else None
PW = os.environ.get('AR_MEDICO_PASSWORD')
if not PW:
    print('FALTA AR_MEDICO_PASSWORD'); sys.exit(2)
PREV = ROOT / 'previews'
PREV.mkdir(exist_ok=True)

httpd = None
if not B:
    os.chdir(ROOT)
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    httpd = socketserver.TCPServer(('127.0.0.1', 0), H)
    httpd.allow_reuse_address = True
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    B = f'http://127.0.0.1:{port}'
    print('servidor local', B)

from playwright.sync_api import sync_playwright

res = []
def check(c, m):
    res.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m)
    return c

errs = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome',
                          args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
                                '--no-sandbox', '--ignore-gpu-blocklist'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 800})
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
    pg.on('console', lambda m: errs.append(f'console.{m.type}: {m.text}') if m.type == 'error' else None)
    pg.goto(B + '/index.html?nohero')
    pg.wait_for_selector('#gatePw')
    pg.fill('#gatePw', PW)
    pg.press('#gatePw', 'Enter')
    pg.wait_for_function('window.__ready===true && window.__case==="d.bin"', timeout=90000)
    pg.wait_for_timeout(800)
    check(pg.evaluate("window.__case") == 'd.bin', '1. caso de ejemplo abierto')

    # tab hallazgos
    pg.click('#leftTabs [data-tab="findings"]')
    pg.wait_for_timeout(400)
    body = pg.inner_text('#tab-findings')
    check('Propuesta de IA — pendiente de su confirmación.' in body, '2. etiqueta de propuesta de IA visible')
    check('Esta herramienta muestra una vista 3D' in body, '3. descargo clínico visible')
    check(pg.locator('.badge.rev.preliminar').count() >= 1, '4. insignia PRELIMINAR')
    check(pg.locator('.badge.rev.descartada').count() == 0 and pg.locator('[data-f]').count() == 2, '5. ejemplo: 2 hallazgos ficticios, ninguno descartado')
    check('Confirmar' in body and 'Descartar' in body and 'Modificar' in body and 'Dejar pendiente' in body, '6. botones Confirmar / Descartar / Modificar / Dejar pendiente')
    check('Informe preliminar' in body, '7. recuento: informe preliminar, no mezcla sin etiqueta')
    check('quiste hepático' in body.lower() and 'nódulo pulmonar' in body.lower() and 'ficticio' in body.lower(), '8. hallazgos de ejemplo: quiste hepático y nódulo pulmonar (ficticio)')
    pg.screenshot(path=str(PREV / 'ia_review_lista.png'))

    # seleccionar H1 y confirmar
    pg.click('[data-f="H1"]')
    pg.wait_for_timeout(300)
    pg.locator('[data-rev="confirmada"][data-fid="H1"]:not([data-aid])').first.click()
    pg.wait_for_timeout(700)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H1').review.status") == 'confirmada', '9. H1 confirmada en el visor')
    check('Confirmó este hallazgo' in (pg.inner_text('#toast') + pg.inner_text('#tab-findings')), '10. toast de confirmación')
    check(pg.locator('[data-f="H1"] .badge.rev.confirmada').count() >= 1, '11. insignia CONFIRMADA en H1')
    pg.screenshot(path=str(PREV / 'ia_review_confirmada.png'))

    # descartar H2 sin nota → no debe pasar
    pg.locator('[data-rev="descartada"][data-fid="H2"]:not([data-aid])').first.click()
    pg.wait_for_selector('#rnoteVal')
    pg.click('#modalBody [data-act="ok"]')
    pg.wait_for_timeout(300)
    check(pg.locator('#rnoteVal').count() == 1 and 'obligatorio' in pg.inner_text('#modalBody').lower(), '12. descartar exige nota')
    pg.fill('#rnoteVal', 'No coincide con el corte de ejemplo.')
    pg.click('#modalBody [data-act="ok"]')
    pg.wait_for_timeout(700)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H2').review.status") == 'descartada', '13. H2 descartada con nota')
    check('No coincide con el corte de ejemplo.' in pg.inner_text('#tab-findings'), '14. la nota de descarte queda en el expediente')
    pg.screenshot(path=str(PREV / 'ia_review_descartada.png'))

    # dejar pendiente H1 (ya confirmada: el médico cambia de opinión)
    pg.click('[data-f="H1"]'); pg.wait_for_timeout(300)
    pg.locator('[data-rev="pendiente"][data-fid="H1"]:not([data-aid])').first.click()
    pg.wait_for_selector('#rnoteVal')
    pg.fill('#rnoteVal', 'Lo reviso en la siguiente consulta.')
    pg.click('#modalBody [data-act="ok"]')
    pg.wait_for_timeout(700)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H1').review.status") == 'pendiente', '15. H1 pendiente')
    pg.screenshot(path=str(PREV / 'ia_review_pendiente.png'))

    # historial de H1 muestra revisión
    pg.evaluate("viewer.select('H1')")
    pg.wait_for_timeout(200)
    pg.click('[data-fhist="H1"]')
    pg.wait_for_selector('.hent')
    hist = pg.inner_text('#modalBody')
    check('Revisión médica' in hist or 'confirmada' in hist, '16. historial (kind revision) visible')
    pg.screenshot(path=str(PREV / 'ia_review_historial.png'))
    pg.keyboard.press('Escape')
    pg.evaluate("document.getElementById('modal').hidden=true")

    # acción sugerida de H1 (si sigue visible; H1 ya confirmada pero la acción sigue propuesta)
    n_act = pg.locator('[data-rev="confirmada"][data-fid="H1"][data-aid]').count()
    if n_act:
        pg.locator('[data-rev="confirmada"][data-fid="H1"][data-aid]').first.click()
        pg.wait_for_timeout(600)
        st = pg.evaluate(" (viewer.findings.find(f=>f.id==='H1').suggested_actions||[])[0]?.review?.status ")
        check(st == 'confirmada', '17. acción sugerida confirmada por separado')
    else:
        check(True, '17. (sin botón de acción en H1; se omite)')

    clean_errs = [e for e in errs if 'favicon' not in e]
    print('errores de consola/página:', clean_errs[:8] or 'ninguno')
    check(not clean_errs, '0. sin errores de consola')
    ctx.close(); b.close()

if httpd:
    httpd.shutdown()
print(f'\nRESULTADO UI: {sum(res)}/{len(res)} OK')
sys.exit(0 if all(res) else 1)

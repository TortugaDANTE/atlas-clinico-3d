import base64, sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox'])
    pg = b.new_page()
    pg.on('console', lambda m: print('console:', m.text))
    pg.on('pageerror', lambda e: print('pageerror:', e))
    pg.goto('http://127.0.0.1:8765/tools/export.html')
    pg.wait_for_function('window.ready===true', timeout=20000)
    r = pg.evaluate('window.exportAll()')
    open('assets/generic_abdomen.glb','wb').write(base64.b64decode(r['full']))
    open('assets/generic_abdomen_ar.glb','wb').write(base64.b64decode(r['ar']))
    b.close()

import sys, json
from playwright.sync_api import sync_playwright
W,H = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv)>2 else (1280,800)
out = sys.argv[3] if len(sys.argv)>3 else '/tmp/probe.png'
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--ignore-gpu-blocklist'])
    pg = b.new_page(viewport={'width':W,'height':H})
    logs=[]
    pg.on('console', lambda m: logs.append(f'{m.type}: {m.text}'))
    pg.on('pageerror', lambda e: logs.append(f'pageerror: {e}'))
    pg.goto('http://127.0.0.1:8765/index.html?nohero')
    try: pg.wait_for_function('window.__ready===true', timeout=60000)
    except Exception as e: print('NOT READY', e)
    pg.wait_for_timeout(1500)
    pg.screenshot(path=out)
    print('\n'.join(logs)); print(pg.evaluate('window.__errors'))
    b.close()

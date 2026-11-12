#!/usr/bin/env python3
"""Headless desktop + phone checks for the generic full-body example model.

Requires AR_MEDICO_PASSWORD. Serves the worktree locally; never prints the password.
"""
import os, sys, time, json, threading, http.server, socketserver
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get('TEST_ROOT') or Path(__file__).resolve().parents[2])
os.chdir(ROOT)
PW = os.environ.get('AR_MEDICO_PASSWORD')
if not PW:
    print('FALTA AR_MEDICO_PASSWORD'); sys.exit(2)

PORT = int(os.environ.get('TEST_PORT') or 8766)
OUT = ROOT / 'previews'
OUT.mkdir(exist_ok=True)
EXPECTED = [
    'piel', 'pared_abdominal', 'musculos', 'columna', 'costillas', 'pelvis',
    'craneo', 'miembros', 'rinon_derecho', 'rinon_izquierdo', 'ureteres',
    'vejiga', 'prostata', 'aorta', 'vena_cava', 'higado', 'vesicula', 'bazo',
    'estomago', 'pancreas', 'colon', 'intestino_delgado', 'esofago', 'corazon',
    'pulmon_derecho', 'pulmon_izquierdo', 'encefalo',
]
ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
        '--no-sandbox', '--ignore-gpu-blocklist']

class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), H)
httpd.allow_reuse_address = True
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{PORT}/index.html?nohero'
print('serving', URL)

BENIGN = ('THREE.WebGLRenderer', 'Download the React DevTools', 'Failed to load resource')

def is_bad(line: str) -> bool:
    low = line.lower()
    if any(b.lower() in low for b in BENIGN):
        return False
    return line.startswith('error:') or line.startswith('pageerror:') or 'error:' in low[:20]


def run(suffix, W, H, mobile=False):
    logs, result = [], {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=ARGS)
        ctx = b.new_context(viewport={'width': W, 'height': H},
                            device_scale_factor=2 if mobile else 1,
                            is_mobile=mobile, has_touch=mobile,
                            user_agent=('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) '
                                        'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 '
                                        'Mobile/15E148 Safari/604.1') if mobile else None)
        pg = ctx.new_page()
        pg.on('console', lambda m: logs.append(f'{m.type}: {m.text}'))
        pg.on('pageerror', lambda e: logs.append(f'pageerror: {e}'))
        pg.goto(URL, wait_until='domcontentloaded')
        pg.wait_for_selector('#gatePw', timeout=30000)
        pg.fill('#gatePw', PW)
        pg.press('#gatePw', 'Enter')
        pg.wait_for_function('window.__ready===true', timeout=120000)
        pg.wait_for_timeout(1500)
        ev = pg.evaluate

        ids = ev("[...viewer.organs.keys()]")
        result['organs'] = ids
        result['missing'] = [i for i in EXPECTED if i not in ids]
        result['extra'] = [i for i in ids if i not in EXPECTED]
        result['case'] = ev("window.__case")
        result['n_findings'] = ev("viewer.findings.length")
        result['finding_pos'] = ev("Object.fromEntries(viewer.findings.map(f=>[f.id,[+f.pos.x.toFixed(2),+f.pos.y.toFixed(2),+f.pos.z.toFixed(2)]]))")
        # H1 (quiste) sobre el hígado y H2 (nódulo) sobre el pulmón izquierdo (caja envolvente)
        result['kidney_ok'] = ev("""(()=>{
          const rk=viewer.organs.get('higado'), lk=viewer.organs.get('pulmon_izquierdo');
          const box=o=>{const g=o.real.geometry; g.computeBoundingBox(); const b=g.boundingBox; return {min:[b.min.x,b.min.y,b.min.z], max:[b.max.x,b.max.y,b.max.z]};};
          const inside=(p,b,pad=8)=>p[0]>=b.min[0]-pad&&p[0]<=b.max[0]+pad&&p[1]>=b.min[1]-pad&&p[1]<=b.max[1]+pad&&p[2]>=b.min[2]-pad&&p[2]<=b.max[2]+pad;
          const br=box(rk), bl=box(lk);
          const pos=Object.fromEntries(viewer.findings.map(f=>[f.id,[f.pos.x,f.pos.y,f.pos.z]]));
          return {rk:br, lk:bl, H1: inside(pos.H1,br), H2: inside(pos.H2,bl)};
        })()""")

        # abdomen view
        ev("document.getElementById('hero')?.classList.add('gone')")
        ev("viewer.showAll(); viewer.resetView();")
        pg.wait_for_timeout(900)
        pg.screenshot(path=str(OUT / f'modelo_ejemplo_abdomen_{suffix}.png'))

        # zoom out to full body
        ev("""(()=>{const v=viewer; const t=v.defaultView.target.clone();
          const d=v.defaultView.pos.clone().sub(v.defaultView.target).normalize().multiplyScalar(2800);
          v.camera.position.copy(t).add(d); v.controls.target.copy(t); v.controls.update();})()""")
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(OUT / f'modelo_ejemplo_cuerpo_{suffix}.png'))

        # toggle liver off/on
        ev("viewer.setOrganVisible('higado', false)")
        vis = ev("viewer.organs.get('higado').visible")
        ev("viewer.setOrganVisible('higado', true)")
        vis2 = ev("viewer.organs.get('higado').visible")
        result['toggle_liver'] = (vis is False and vis2 is True)

        # system toggle
        ev("viewer.setSystemVisible('respiratorio', false)")
        result['lungs_off'] = ev("!viewer.organs.get('pulmon_derecho').visible && !viewer.organs.get('pulmon_izquierdo').visible")
        ev("viewer.setSystemVisible('respiratorio', true)")

        # isolate + explode
        ev("""(()=>{const v=viewer; v.showAll(); v.isolate('higado');
          document.getElementById('explode').value=40; v.setExplode(0.4); v.select('H1');})()""")
        ev("viewer.flyToFinding('H1')")
        pg.wait_for_timeout(900)
        result['isolated'] = ev("viewer.isolated")
        pg.screenshot(path=str(OUT / f'modelo_ejemplo_rinon_{suffix}.png'))

        ev("viewer.showAll(); viewer.setExplode(0); document.getElementById('explode').value=0; viewer.resetView();")
        # layers / about attribution
        if mobile:
            if pg.locator('#mnav [data-sheet=layers]').count():
                pg.click('#mnav [data-sheet=layers]')
                pg.wait_for_timeout(400)
        else:
            if pg.locator('#leftTabs [data-tab=layers]').count():
                pg.click('#leftTabs [data-tab=layers]')
                pg.wait_for_timeout(400)
        pg.screenshot(path=str(OUT / f'modelo_ejemplo_capas_{suffix}.png'))

        # case tab attribution
        if mobile:
            if pg.locator('#mnav [data-sheet=case]').count():
                pg.click('#mnav [data-sheet=case]')
        else:
            if pg.locator('#leftTabs [data-tab=case]').count():
                pg.click('#leftTabs [data-tab=case]')
        pg.wait_for_timeout(400)
        body = ev("document.getElementById('tab-case')?.innerText || ''")
        result['attribution_in_case'] = 'BodyParts3D' in body and 'CC Attribution 4.0' in body
        pg.screenshot(path=str(OUT / f'modelo_ejemplo_ficha_{suffix}.png'))

        # About
        ev("document.getElementById('btnAbout')?.click()")
        pg.wait_for_timeout(400)
        about = ev("document.getElementById('aboutBody')?.innerText || ''")
        result['attribution_in_about'] = 'BodyParts3D' in about and 'CC Attribution 4.0' in about
        ev("document.getElementById('about')?.setAttribute('hidden','')")

        # AR button
        btn = ev("""(()=>{const b=document.getElementById('btnAR');
          return b ? {hidden: b.hidden, title: b.title || b.getAttribute('title') || '', text: b.textContent.trim()} : null;})()""")
        result['ar_button'] = btn
        # model-viewer for phone path: calling ensureMV if it exists (example case uses ga.bin)
        ar_state = ev("""(async()=>{
          try {
            if (typeof ensureMV === 'function') {
              const el = await ensureMV();
              return {has: !!el, src: !!(el && el.getAttribute('src')), tag: el && el.tagName};
            }
            const el = document.querySelector('model-viewer');
            return {has: !!el, src: !!(el && el.getAttribute('src')), tag: el && el.tagName, note: 'ensureMV not global'};
          } catch (e) { return {error: String(e)}; }
        })()""")
        result['model_viewer'] = ar_state

        ev("viewer.showAll(); viewer.resetView();")
        pg.wait_for_timeout(400)
        b.close()

    bad = [x for x in logs if is_bad(x)]
    result['console_bad'] = bad
    result['console_n'] = len(logs)
    return result

def ok_report(label, r):
    fails = []
    if r['missing']:
        fails.append(f"missing organs {r['missing']}")
    if r['case'] != 'd.bin':
        fails.append(f"case {r['case']}")
    if r['n_findings'] != 2:
        fails.append(f"findings {r['n_findings']}")
    ko = r['kidney_ok']
    for k in ('H1', 'H2'):
        if not ko.get(k):
            fails.append(f"{k} not on its organ")
    if not r['toggle_liver']:
        fails.append('liver toggle failed')
    if not r['lungs_off']:
        fails.append('lung system toggle failed')
    if r['isolated'] != 'higado':
        fails.append(f"isolate {r['isolated']}")
    if not r['attribution_in_case']:
        fails.append('no attribution in case tab')
    if not r['attribution_in_about']:
        fails.append('no attribution in about')
    if not r['ar_button']:
        fails.append('no AR button')
    if r['console_bad']:
        fails.append('console: ' + ' | '.join(r['console_bad'][:6]))
    print(f'=== {label} ===')
    print(json.dumps({k: r[k] for k in r if k != 'finding_pos'}, indent=2, default=str)[:4000])
    if fails:
        print('FAIL', label, fails)
    else:
        print('PASS', label)
    return fails

all_fails = []
all_fails += ok_report('desktop', run('desktop', 1280, 800, False))
all_fails += ok_report('phone', run('phone', 390, 844, True))
httpd.shutdown()
print('screenshots:')
for p in sorted(OUT.glob('modelo_ejemplo_*.png')):
    print(' ', p, p.stat().st_size)
if all_fails:
    print('OVERALL FAIL', all_fails)
    sys.exit(1)
print('OVERALL PASS')

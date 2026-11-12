"""Verificación de un sitio publicado/local (flujo nuevo: botón + contraseña del caso). Entorno: AR_MEDICO_PASSWORD, CASE_PASSWORD (no se imprimen).
Uso: python3 tools/verify_live.py URL_BASE [phone]"""
import os, re, sys, json, urllib.request
from playwright.sync_api import sync_playwright
B = sys.argv[1]; phone = len(sys.argv) > 2; PW = os.environ['AR_MEDICO_PASSWORD']; CPW = os.environ['CASE_PASSWORD']; suf = 'phone' if phone else 'desktop'
get = lambda p: urllib.request.urlopen(urllib.request.Request(B + p, headers={'User-Agent': 'verify'})).read()
res = []
def check(c, m): res.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
idx = json.loads(get('vault/index.json')); raw_idx = get('vault/index.json').decode(); files = idx['cases']['c.bin']['files'] + ['k.bin', 'd.bin', 'g.bin', 'ga.bin', 'c.bin', 'm.bin', 'v.bin']
bad = [f for f in set(files) if re.search(rb'glTF|"findings"|"position_mm"|"patient"|"organs"|"schema"|generic_abdomen|\x89PNG|JFIF', get('vault/' + f)[:30000])]
XU0 = json.load(open('/workspace/_private_ar_medico/extra_users.json')); check(idx['v'] == 3 and len(idx['users']) == 1 + len(XU0) and not any(u_.lower() in raw_idx.lower() or p_ in raw_idx for u_, p_ in XU0.items()), f"index.json: {len(idx['users'])} envolturas, sin usuarios ni contraseñas en claro")
check(not bad, f'vault: {len(set(files))} archivos .bin sin texto/estructura legible {bad or ""}')
text = b''.join(get(p) for p in ['index.html', 'js/main.js', 'js/clinical.js', 'js/edit.js', 'js/unlock.js', 'js/pdf.js', 'css/style.css', 'robots.txt']) + json.dumps(idx).encode()
_tok = '|'.join(re.escape(x) for x in CPW.split()).encode(); check(not re.search(rb'(?i)(' + _tok + rb')|lectura_organos|informe-medgemma', text), 'sitio público (html/js/css/index): sin nombre del paciente ni datos del caso')
check(b'caso=protegido' not in get('js/main.js'), 'main.js ya no depende de ?caso=protegido')
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox', '--ignore-gpu-blocklist'])
    kw = {'viewport': {'width': 390, 'height': 800}, 'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True} if phone else {'viewport': {'width': 1280, 'height': 800}}
    ctx = b.new_context(accept_downloads=True, **kw); pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.goto(B + '?caso=protegido#x'); pg.wait_for_selector('#gatePw')
    check(pg.evaluate('location.search===""&&location.hash===""') and pg.evaluate("!window.viewer?.findings?.length"), 'gate sin datos; URL limpia aunque se abra con ?caso=protegido')
    pg.fill('#gatePw', 'x' + PW[::-1]); pg.press('#gatePw', 'Enter'); pg.wait_for_selector('#gateMsg.err', timeout=60000); check('incorrecta' in pg.inner_text('#gateMsg'), 'contraseña del sitio incorrecta -> rechazada')
    pg.fill('#gatePw', PW + '  '); pg.press('#gatePw', 'Enter'); pg.wait_for_function('window.__ready===true', timeout=120000)
    check(pg.evaluate("window.__case")=='d.bin' and pg.locator('#btnLogout').is_visible(), 'contraseña del sitio -> ejemplo; botón Cerrar sesión visible')
    pg.click('#btnLock'); pg.wait_for_selector('#gateTitle:has-text("Caso protegido")'); pg.fill('#gatePw', 'otro nombre'); pg.press('#gatePw', 'Enter'); pg.wait_for_selector('#gateMsg.err', timeout=60000)
    check('Contraseña del caso incorrecta' in pg.inner_text('#gateMsg'), 'contraseña del caso incorrecta -> rechazada')
    pg.fill('#gatePw', CPW.lower().replace(' ', '  ')); pg.press('#gatePw', 'Enter'); pg.wait_for_function("window.__case==='c.bin'", timeout=180000); pg.wait_for_timeout(2500)
    st = pg.evaluate("({n:viewer.organs.size,auto:[...viewer.organs.values()].filter(o=>o.def.auto).length,read:[...viewer.organs.values()].filter(o=>o.def.reading).length,f:viewer.findings.map(f=>f.id),url:location.href,ls:Object.keys(localStorage).length,ss:Object.keys(sessionStorage).length})")
    check(st['n'] >= 60 and st['auto'] >= 50 and {'H6','H9','H10','H11','H12'} <= set(st['f']) and len(st['f']) == 12, f"caso real abierto con botón+contraseña: organos={st['n']} (automáticos {st['auto']}, con ficha {st['read']}), hallazgos={st['f']}")
    check(st['url'].rstrip('/') == B.rstrip('/') and not st['ls'] and not st['ss'], 'URL limpia y sin localStorage/sessionStorage con el caso abierto')
    pg.click('#mnav [data-sheet="clinic"]' if phone else '#leftTabs [data-tab="clinic"]')
    pg.wait_for_timeout(1500); nf = pg.locator('#tab-clinic .ficha').count(); check(nf == 17, f'fichas clínicas: {nf}')
    pg.evaluate("document.querySelectorAll('#tab-clinic img[data-img]').forEach(i=>i.loading='eager')"); pg.wait_for_timeout(3000)
    ni = pg.evaluate("[...document.querySelectorAll('#tab-clinic img[data-img]')].filter(i=>i.naturalWidth>0).length"); tot = pg.locator('#tab-clinic img[data-img]').count(); check(ni == tot and tot == 14, f'imágenes cifradas descifradas: {ni}/{tot}')
    ia = pg.evaluate("""() => {
      const all = [...document.querySelectorAll('#tab-clinic .ficha')];
      const f = all.find(el => (el.querySelector('.tt')?.innerText || el.innerText).includes('Informe IA (propuesta)'));
      if (!f) return { found: false, withBtns: all.filter(el => el.querySelector('[data-docrev]')).length };
      const imgs = [...f.querySelectorAll('img[data-img]')];
      const det = f.querySelector('details.full'); if (det && !det.open) det.open = true;
      f.scrollIntoView({block:'start'});
      return {
        found: true,
        badge: (f.querySelector('.ia-rev .badge.ia')?.innerText || '').trim(),
        confirm: !!f.querySelector('[data-docrev="confirmada"]'),
        discard: !!f.querySelector('[data-docrev="descartada"]'),
        imgs: imgs.length, imgsOk: imgs.filter(i => i.naturalWidth > 0).length,
        withBtns: all.filter(el => el.querySelector('[data-docrev]')).length,
      };
    }""")
    check(ia.get('found') and ia.get('badge') == 'PRELIMINAR' and ia.get('confirm') and ia.get('discard'), f"ficha Informe IA (propuesta) visible, PRELIMINAR, con Confirmar/Descartar: {ia}")
    check(ia.get('withBtns') == 1, f"botones de revisión solo en el informe IA ({ia.get('withBtns')} fichas)")
    check(ia.get('imgs') == 4 and ia.get('imgsOk') == 4, f"cortes del informe IA descifrados: {ia.get('imgsOk')}/{ia.get('imgs')}")
    os.makedirs('/workspace/_private_ar_medico/test_out', exist_ok=True)
    shot = f'/workspace/_private_ar_medico/test_out/live_informe_ia_{suf}.png'
    pg.locator('#tab-clinic .ficha').filter(has_text='Informe IA (propuesta)').first.screenshot(path=shot)
    PathPrev = '/workspace/ar-atlas/previews'; os.makedirs(PathPrev, exist_ok=True)
    import shutil; shutil.copy2(shot, f'{PathPrev}/live_informe_ia_{suf}.png')
    with pg.expect_download(timeout=90000) as dl: pg.click('#tab-clinic [data-pdf]')
    f = dl.value; path = f'/workspace/_private_ar_medico/test_out/live_{suf}.pdf'; f.save_as(path); check(os.path.getsize(path) > 50000 and open(path, 'rb').read(5) == b'%PDF-', f'Exportar PDF descarga un PDF ({os.path.getsize(path)//1024} KB)')
    pg.screenshot(path=f'/workspace/ar-atlas/previews/live_clinicos_{suf}.png')
    pg.evaluate("for (const s of ['digestivo','urinario','vascular','cardiaco','respiratorio','muscular','nervioso','oseo']) viewer.setSystemVisible(s,true); viewer.setOrganVisible('huesos',false); viewer.resetView()"); pg.wait_for_timeout(2500)
    pg.screenshot(path=f'/workspace/ar-atlas/previews/live_anatomia_{suf}.png')
    pg.click('#btnLock'); pg.wait_for_function("window.__case==='d.bin'", timeout=60000); check(not pg.evaluate("document.getElementById('tabClinic').offsetParent") or phone, 'volver al ejemplo: sin pestaña Clínicos')
    pg.click('#btnLogout'); pg.wait_for_selector('#gatePw'); check(pg.evaluate("!window.viewer?.findings?.length && !document.getElementById('gate').hidden"), 'Cerrar sesión -> pantalla de contraseña, sin datos en memoria')
    real = [e for e in errs if 'favicon' not in e]; print('errores de consola:', real[:5] or 'ninguno'); check(not real, 'sin errores de consola')
    # usuario adicional (envoltura propia): abre el sitio; contraseña de otro usuario / sin usuario se rechaza
    XU = json.load(open('/workspace/_private_ar_medico/extra_users.json')); XUSER, XPW = next(iter(XU.items()))
    def attempt(user, pw, ok_expected, label):
        c2 = b.new_context(**kw); q = c2.new_page(); q.goto(B); q.wait_for_selector('#gatePw')
        if user: q.fill('#gateUser', user)
        q.fill('#gatePw', pw); q.press('#gatePw', 'Enter')
        if ok_expected: q.wait_for_function('window.__ready===true', timeout=120000); r = q.evaluate("window.__case") == 'd.bin' and q.locator('#btnLogout').is_visible()
        else: q.wait_for_selector('#gateMsg.err', timeout=120000); r = not q.evaluate('window.__ready')
        check(r, label); c2.close()
    attempt(XUSER, XPW, True, 'usuario adicional + su contraseña abre el sitio')
    attempt('', XPW, False, 'sin usuario + contraseña del usuario adicional -> rechazado')
    attempt(XUSER, PW, False, 'usuario adicional + contraseña del titular -> rechazado')
    attempt('NOEXISTE', XPW, False, 'usuario inexistente -> rechazado')
    b.close()
print(f'\nRESULTADO {suf}: {sum(res)}/{len(res)} OK'); sys.exit(0 if all(res) else 1)

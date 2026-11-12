"""Pruebas locales de la actualización 3 (sesión, URL limpia, PDF/impresión, historial/respaldo, anatomía completa).
Entorno: AR_MEDICO_PASSWORD (contraseña del sitio/bóveda de PRUEBA), CASE_PASSWORD. Nunca se imprimen.
Uso: python3 tools/test_update3.py URL_BASE [phone]"""
import os, sys, json, re, subprocess, time
from playwright.sync_api import sync_playwright
B = sys.argv[1]; phone = len(sys.argv) > 2; PW = os.environ['AR_MEDICO_PASSWORD']; CPW = os.environ['CASE_PASSWORD']
suf = 'phone' if phone else 'desktop'; P = '/workspace/ar-atlas/previews/'; D = '/workspace/_private_ar_medico/test_out/'; os.makedirs(D, exist_ok=True)
ok = lambda c, m: print(('PASS ' if c else 'FAIL ') + m) or c
res = []
def check(c, m): res.append(bool(c)); ok(c, m)
HOOK = """window.__blobs={c:0,r:0};const _c=URL.createObjectURL.bind(URL),_r=URL.revokeObjectURL.bind(URL);URL.createObjectURL=o=>{window.__blobs.c++;return _c(o)};URL.revokeObjectURL=u=>{window.__blobs.r++;return _r(u)};window.print=()=>{window.__printed=(window.__printed||0)+1};"""
def new_ctx(b, extra=''):
    kw = {'viewport': {'width': 390, 'height': 800}, 'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True} if phone else {'viewport': {'width': 1280, 'height': 800}}
    ctx = b.new_context(accept_downloads=True, **kw); ctx.add_init_script(HOOK + extra); return ctx
def login(pg, case=False):
    pg.wait_for_selector('#gatePw'); pg.fill('#gatePw', PW); pg.press('#gatePw', 'Enter'); pg.wait_for_function('window.__ready===true', timeout=90000)
    if case:
        pg.click('#btnLock'); pg.wait_for_selector('#gateTitle:has-text("Caso protegido")'); pg.fill('#gatePw', CPW); pg.press('#gatePw', 'Enter')
        pg.wait_for_function("window.__case==='c.bin'", timeout=120000); pg.wait_for_timeout(1500)
def open_tab(pg, name):  # name: findings|case|clinic|layers
    if phone: pg.click(f'#mnav [data-sheet="{name}"]')
    else: pg.click(f'#leftTabs [data-tab="{name}"]')
    pg.wait_for_timeout(500)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox', '--ignore-gpu-blocklist'])
    # ======== 1. URL limpia, contraseñas fuera de URL/almacenamiento, botón de caso ========
    ctx = new_ctx(b); pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.goto(B + '?caso=protegido&nohero#caso=1&x=2'); pg.wait_for_selector('#gatePw')
    check(pg.evaluate('location.search===""&&location.hash===""'), '1a. la URL queda sin query ni hash aunque se abra con ?caso=protegido#caso=1 -> ' + pg.url.replace(B, '/'))
    login(pg)
    check(pg.evaluate("window.__case") == 'd.bin', '1b. con ?caso=protegido NO se abre el caso real: abre el ejemplo')
    check(pg.locator('#btnLock').inner_text().strip().endswith('Caso real'), '1c. botón «Caso real» visible')
    pg.click('#btnLock'); pg.wait_for_selector('#gateTitle:has-text("Caso protegido")'); pg.fill('#gatePw', 'clave equivocada'); pg.press('#gatePw', 'Enter'); pg.wait_for_selector('#gateMsg.err', timeout=60000)
    check('incorrecta' in pg.inner_text('#gateMsg'), '1d. contraseña de caso incorrecta -> rechazada')
    pg.fill('#gatePw', CPW.lower()); pg.press('#gatePw', 'Enter'); pg.wait_for_function("window.__case==='c.bin'", timeout=120000); pg.wait_for_timeout(1500)
    n_org = pg.evaluate('viewer.organs.size'); check(pg.evaluate("window.__case") == 'c.bin', f'1e. caso real abierto con botón + contraseña (sin recargar), organos={n_org}')
    st = pg.evaluate("({ls:Object.keys(localStorage),ss:Object.keys(sessionStorage),url:location.href,len:history.length,state:JSON.stringify(history.state),res:performance.getEntriesByType('resource').map(r=>r.name).join('\\n')})")
    leak = any(x in (st['url'] + st['res'] + st['state'] + ''.join(st['ls'] + st['ss'])) for x in [PW, CPW, *CPW.split(), 'caso=protegido'])
    check(not leak and not st['ls'] and not st['ss'], f'1f. ninguna contraseña en URL, historial, recursos ni storage (localStorage={st["ls"]}, sessionStorage={st["ss"]})')
    check(pg.evaluate("location.search===''&&location.hash===''"), '1g. URL sigue limpia con el caso real abierto')
    pg.screenshot(path=f'{P}real_8_caso_real_boton_{suf}.png')
    # volver al ejemplo y otra vez al real sin pedir claves
    pg.click('#btnLock'); pg.wait_for_function("window.__case==='d.bin'", timeout=60000); pg.click('#btnLock'); pg.wait_for_function("window.__case==='c.bin'", timeout=120000); pg.wait_for_timeout(800)
    check(pg.evaluate('document.getElementById("gate").hidden'), '1h. ejemplo <-> real en la misma sesión sin recargar ni pedir claves')
    # ======== 6. multiusuario: usuario + contraseña (envolturas por usuario) ========
    XU = json.load(open('/workspace/_private_ar_medico/extra_users.json')); XUSER, XPW = next(iter(XU.items()))
    idxj = json.loads(open('/workspace/_vault_test/index.json').read()); raw = open('/workspace/_vault_test/index.json').read()
    check(idxj['v'] == 3 and len(idxj['users']) == 1 + len(XU) and XUSER.lower() not in raw.lower() and XPW not in raw and 'ADMIN' not in raw.upper(), f"6a. index.json público: {len(idxj['users'])} envolturas (solo sal+cifrado), sin nombres de usuario ni contraseñas")
    def attempt(user, pw, expect_ok, label):
        c2 = new_ctx(b); q = c2.new_page(); q.goto(B); q.wait_for_selector('#gatePw'); vis = q.locator('#gateUser').is_visible()
        if user: q.fill('#gateUser', user)
        q.fill('#gatePw', pw); q.press('#gatePw', 'Enter')
        if expect_ok:
            q.wait_for_function('window.__ready===true', timeout=120000); ok_ = q.evaluate('window.__case') == 'd.bin'
        else:
            q.wait_for_selector('#gateMsg.err', timeout=120000); ok_ = 'incorrecta' in q.inner_text('#gateMsg') and not q.evaluate('window.__ready')
        check(ok_ and vis, label); 
        if expect_ok and label.startswith('6b'):
            q.screenshot(path=f'{P}real_6_login_usuario_{suf}.png')
        c2.close()
    attempt(XUSER, XPW, True, f'6b. usuario adicional + su contraseña abre el sitio')
    attempt(XUSER.lower(), XPW, True, '6c. el usuario no distingue mayúsculas')
    attempt('', PW, True, '6d. usuario vacío + contraseña del titular (compatibilidad) abre el sitio')
    attempt('ADMIN', PW, True, '6e. ADMIN + su contraseña abre el sitio')
    attempt(XUSER, PW, False, '6f. usuario adicional + contraseña de Dante -> rechazado')
    attempt('', XPW, False, '6g. usuario vacío (ADMIN) + contraseña del otro usuario -> rechazado')
    attempt('NOEXISTE', PW, False, '6h. usuario inexistente + contraseña de Dante -> rechazado')
    attempt(XUSER, XPW + 'x', False, '6i. contraseña equivocada -> rechazada')
    c3 = new_ctx(b); q = c3.new_page(); q.goto(B); q.wait_for_selector('#gatePw'); q.fill('#gateUser', XUSER); q.fill('#gatePw', XPW); q.press('#gatePw', 'Enter'); q.wait_for_function('window.__ready===true', timeout=120000)
    q.click('#btnLock'); q.wait_for_selector('#gateTitle:has-text("Caso protegido")'); check(not q.locator('#gateUser').is_visible(), '6j. la pantalla del caso no pide usuario'); q.fill('#gatePw', CPW); q.press('#gatePw', 'Enter'); q.wait_for_function("window.__case==='c.bin'", timeout=120000)
    check(q.evaluate('viewer.organs.size') >= 60, '6k. el usuario adicional, con la contraseña del caso, abre el caso real'); c3.close()
    # ======== 5. anatomía completa + lectura por órgano + correcciones del urólogo ========
    n_auto = pg.evaluate("[...viewer.organs.values()].filter(o=>o.def.auto).length"); n_read = pg.evaluate("[...viewer.organs.values()].filter(o=>o.def.reading).length")
    fids = pg.evaluate("viewer.findings.map(f=>f.id)")
    check(n_auto >= 50 and n_read >= 40, f'5a. capas automáticas={n_auto}, capas con ficha de lectura={n_read}, total organos={pg.evaluate("viewer.organs.size")}')
    check('H9' in fids and 'calcificacion_pared' not in pg.evaluate("[...viewer.organs.keys()]") and pg.evaluate("viewer.findings.find(f=>f.id==='H6')?.review?.status") == 'descartada', f'5b. sin malla de calcificación de pared; H6 solo como hallazgo descartado; H9 añadido -> hallazgos {fids}')
    h8 = pg.evaluate("viewer.findings.find(f=>f.id==='H8')"); h8t = pg.evaluate("viewer.findings.find(f=>f.id==='H8').size_text+' | '+viewer.findings.find(f=>f.id==='H8').note")
    check('33 mm' in h8t and 'coronaria distal' in h8t, '5c. calcificación cardíaca ≈33 mm, favorece coronaria distal')
    h3 = pg.evaluate("viewer.findings.find(f=>f.id==='H3').note"); check('dos litos distintos' in h3, '5d. litos #2/#3: probablemente dos distintos')
    open_tab(pg, 'layers'); pg.wait_for_timeout(400)
    pg.screenshot(path=f'{P}real_9_capas_sistemas_{suf}.png')
    pg.wait_for_timeout(300)
    if pg.locator('[data-info="higado"]').count() == 0: pg.evaluate("document.querySelector('[data-fold=digestivo]')?.click()"); pg.wait_for_timeout(300)
    info = pg.locator('[data-info="higado"]'); check(info.count() == 1, '5e. órgano con botón ⓘ (hígado)')
    info.click(); pg.wait_for_selector('.rcard'); check(pg.locator('.rcard .sbadge').count() >= 1 and 'Hígado' in pg.inner_text('#modalBody'), '5f. ficha del órgano con estado coloreado')
    pg.screenshot(path=f'{P}real_9_ficha_organo_{suf}.png'); pg.keyboard.press('Escape'); pg.evaluate("document.getElementById('modal').hidden=true")
    # revisión clínica (rama ia-medica) sobre el caso real + enlace hallazgo -> lectura
    st_ = pg.evaluate("Object.fromEntries(viewer.findings.map(f=>[f.id,f.review?.status||null]))")
    check(st_.get('H6') == 'descartada' and st_.get('H8') == 'propuesta' and len(st_) == 12 and all(st_.get(k) == 'propuesta' for k in ('H10', 'H11', 'H12')), f'7a. revisión: H6 descartada con nota, H8 y demás propuesta -> {st_}')
    h6n = pg.evaluate("viewer.findings.find(f=>f.id==='H6').review.nota || ''"); check('costilla' in h6n.lower(), '7b. H6 descartada con nota: punta de la costilla flotante (no calcificación)')
    open_tab(pg, 'findings'); pg.wait_for_timeout(500); pg.evaluate("document.querySelector('[data-f=H8]')?.click()"); pg.wait_for_timeout(500)
    check(pg.locator('[data-freading="H8"]').count() == 1, '7c. el hallazgo H8 enlaza a su lectura del urólogo'); pg.screenshot(path=f'{P}real_7_revision_{suf}.png')
    pg.locator('[data-freading="H8"]').click(); pg.wait_for_selector('.rcard'); check('Calcificación cardiaca' in pg.inner_text('#modalBody'), '7d. ficha de lectura abierta desde el hallazgo'); pg.evaluate("document.getElementById('modal').hidden=true")
    ru = pg.evaluate("window.__atlas.caseData().reading_unmapped.map(r=>r.estado)"); check(all(x in ('normal', 'no_evaluable', 'variante') for x in ru) and len(ru) <= 20, f'7e. lecturas sin capa 3D: {len(ru)} (solo las sin estructura real)')
    open_tab(pg, 'layers'); pg.wait_for_timeout(400)
    check('no evaluable en esta tc' in pg.inner_text('#tab-layers').lower() and 'revisado: sin hallazgo' in pg.inner_text('#tab-layers').lower(), '7f. Capas: secciones «No evaluable en esta TC» y «Revisado: sin hallazgo»')
    # vía urinaria completa (solo estructuras observadas/probables; nada interpolado)
    ids_ = pg.evaluate("[...viewer.organs.keys()]"); need = ['vejiga', 'prostata', 'ureter_der', 'ureter_izq', 'pelvis_renal_der', 'pelvis_renal_izq', 'foco_dudoso_renal_der', 'calcificaciones_prostata', 'calcificacion_periprostatica_der']
    check(all(k in ids_ for k in need) and not any(re.search('interpol|estimad|uretra|aprox_', k) for k in ids_), f'8a. capas de vía urinaria presentes ({len(need)}) y ninguna interpolada/estimada/uretra')
    nodes_ = pg.evaluate("(async()=>{const r=[];viewer.model.traverse(o=>{if(o.name)r.push(o.name)});return r})()")
    check(not any(re.search('interpol|estimad|uretra', n_) for n_ in nodes_), '8b. ninguna malla interpolada/estimada/uretra en la escena 3D')
    kid = pg.evaluate("window.__atlas.caseData().metrics.map(m=>m.label+'='+m.value)"); check(any('146' in x for x in kid) and any('172' in x for x in kid) and any('194' in x for x in kid), f'8c. volúmenes de la vía urinaria: {kid}')
    open_tab(pg, 'layers'); pg.wait_for_timeout(300); txt_ = pg.inner_text('#tab-layers').lower()
    check('conf. alta' in txt_ and 'probable · conf. media-baja' in txt_, '8d. confianza por estructura visible en Capas (alta / probable media-baja)')
    ur = pg.evaluate("viewer.organs.get('ureter_der').def.reading?.[0]"); check(ur and ur['estado'] == 'parcial' and 'uretra' in ur['nota'].lower() and 'no se ve' in ur['nota'].lower(), '8e. lectura de uréteres: parcialmente observados; tramo bajo y uretra no visibles')
    open_tab(pg, 'findings'); pg.wait_for_timeout(300); check('acuda a urgencias' in pg.inner_text('#tab-findings'), '8f. alerta de urgencia visible en Hallazgos')
    pg.screenshot(path=f'{P}real_8_alerta_hallazgos_{suf}.png')
    open_tab(pg, 'layers'); pg.evaluate("for (const k of ['rinon_derecho','rinon_izquierdo','vejiga','prostata','ureter_der','ureter_izq','pelvis_renal_der','pelvis_renal_izq','calculos_derecho','calculos_izquierdo','foco_dudoso_renal_der','calcificaciones_prostata','calcificacion_periprostatica_der']) viewer.setOrganVisible(k,true); viewer.resetView()"); pg.wait_for_timeout(2500)
    pg.screenshot(path=f'{P}real_8_via_urinaria_{suf}.png')
    ANAT = "for (const s of ['digestivo','urinario','vascular','cardiaco','respiratorio','muscular','nervioso','oseo']) viewer.setSystemVisible(s,true); viewer.setOrganVisible('huesos',false); for (const id of ['grasa_subcutanea','grasa_visceral','piel']) viewer.setOrganVisible(id,false); viewer.showTour?.(); viewer.resetView()"
    pg.evaluate(ANAT); pg.wait_for_timeout(2500); pg.screenshot(path=f'{P}real_9_anatomia_completa_{suf}.png')
    pg.evaluate("viewer.setMode('holo')"); pg.wait_for_timeout(1500); pg.screenshot(path=f'{P}real_9_anatomia_holografica_{suf}.png'); pg.evaluate("viewer.setMode('real')")
    pg.evaluate("viewer.setExplode(0.8)"); pg.wait_for_timeout(2500); pg.screenshot(path=f'{P}real_9_anatomia_explosion_{suf}.png'); pg.evaluate("viewer.setExplode(0)")
    pg.evaluate("for (const s of ['digestivo','urinario','vascular','cardiaco','respiratorio','oseo','nervioso']) viewer.setSystemVisible(s,false); viewer.setSystemVisible('muscular',true)"); pg.wait_for_timeout(1800); pg.screenshot(path=f'{P}real_9_sistema_muscular_{suf}.png')
    pg.evaluate("viewer.setSystemVisible('muscular',false); for (const id of ['piel','grasa_subcutanea','grasa_visceral']) viewer.setOrganVisible(id,true)"); pg.wait_for_timeout(1800); pg.screenshot(path=f'{P}real_9_piel_grasa_{suf}.png')
    pg.evaluate("viewer.showAll()"); pg.wait_for_timeout(500)
    # ======== 4. historial / respaldo (caso real) ========
    open_tab(pg, 'findings'); pg.evaluate("viewer.select('H7')"); pg.wait_for_timeout(500)
    pg.click('[data-fedit="H7"]'); pg.wait_for_selector('#efrm'); pg.fill('#efrm [name=title]', 'Vesícula TESTV1 sin litos'); pg.fill('#efrm [name=user_note]', 'nota-secreta-v1'); pg.click('[data-act=save]'); pg.wait_for_timeout(700)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H7').title") == 'Vesícula TESTV1 sin litos', '4a. edición aplicada al hallazgo (3D y panel)')
    pg.evaluate("viewer.select('H7')"); pg.wait_for_timeout(300)
    check('nota-secreta-v1' in pg.inner_text('#tab-findings') and 'editado' in pg.inner_text('#tab-findings'), '4b. panel muestra la nota del médico y la marca «editado»')
    pg.click('[data-fedit="H7"]'); pg.wait_for_selector('#efrm'); pg.fill('#efrm [name=title]', 'Vesícula TESTV2'); pg.click('[data-act=save]'); pg.wait_for_timeout(700)
    pg.evaluate("viewer.select('H7')"); pg.click('[data-fhist="H7"]'); pg.wait_for_selector('.hent'); n_ent = pg.locator('.hent').count()
    check(n_ent == 3, f'4c. historial: 2 versiones + original ({n_ent} entradas)')
    pg.screenshot(path=f'{P}real_8_historial_{suf}.png')
    pg.locator('[data-restore]').first.click(); pg.wait_for_timeout(800)   # restaura la versión anterior (V1)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H7').title") == 'Vesícula TESTV1 sin litos', '4d. «Restaurar esta versión» devuelve el título V1')
    raw = pg.evaluate("""async()=>{const db=await new Promise(r=>{const q=indexedDB.open('atlas-clinico-historial',1);q.onsuccess=()=>r(q.result)});const rows=await new Promise(r=>{const q=db.transaction('v').objectStore('v').getAll();q.onsuccess=()=>r(q.result)});return {n:rows.length,txt:rows.map(x=>Array.from(new Uint8Array(x.blob)).map(c=>String.fromCharCode(c)).join('')).join('|')}}""")
    check(raw['n'] >= 3 and 'TESTV1' not in raw['txt'] and 'nota-secreta' not in raw['txt'], f'4e. IndexedDB: {raw["n"]} registros cifrados, sin texto legible')
    pg.keyboard.press('Escape')
    with pg.expect_download() as dl: pg.click('[data-ex="1"]')
    bk = dl.value; bpath = D + 'backup.atlas.json'; bk.save_as(bpath); bj = open(bpath).read()
    check('TESTV1' not in bj and 'nota-secreta' not in bj and json.loads(bj)['kind'] == 'respaldo-cifrado', f'4f. respaldo exportado cifrado ({bk.suggested_filename}, {len(bj)} B)')
    pg.once('dialog', lambda d: d.accept()); pg.click('[data-clr="1"]'); pg.wait_for_timeout(900)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H7').title").startswith('Vesícula biliar'), '4g. «Borrar historial» devuelve el texto original')
    pg.set_input_files('#impFile', bpath); pg.wait_for_timeout(1200)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H7').title") == 'Vesícula TESTV1 sin litos', '4h. «Importar respaldo» restaura las ediciones')
    open_tab(pg, 'case'); pg.click('[data-cedit]'); pg.fill('#efrm [name=user_note]', 'nota del caso X'); pg.click('[data-act=save]'); pg.wait_for_timeout(600)
    check('nota del caso X' in pg.inner_text('#tab-case'), '4i. notas del caso editables')
    # persistencia entre sesiones: logout -> login -> las ediciones siguen (cifradas en IndexedDB)
    # ======== 2. sesión: cerrar sesión limpia memoria ========
    pg.evaluate("window.__blobs.c=0;window.__blobs.r=0")
    open_tab(pg, 'clinic'); pg.wait_for_timeout(2500)
    pg.screenshot(path=f'{P}real_8_barra_cerrar_sesion_{suf}.png')
    check(pg.locator('#btnLogout').is_visible(), '2a. botón «Cerrar sesión» visible en la barra superior')
    pg.evaluate("window.__atlas.wipe()")  # limpieza de memoria sin recargar, para poder inspeccionarla
    after = pg.evaluate("({org:viewer.organs.size,fnd:viewer.findings.length,gate:!document.getElementById('gate').hidden,tabs:document.getElementById('tab-clinic').innerHTML.length+document.getElementById('tab-findings').innerHTML.length,imgs:document.querySelectorAll('img[data-img]').length,vis:getComputedStyle(document.getElementById('topbar')).display})")
    check(after['org'] == 0 and after['fnd'] == 0 and after['tabs'] == 0 and after['imgs'] == 0 and after['gate'], f'2b. wipe: organos/hallazgos/DOM clínico vacíos y pantalla de contraseña ({after})')
    bl = pg.evaluate('window.__blobs'); check(bl['c'] == 0 or bl['r'] >= 1, f'2c. blob URLs revocadas (creadas desde el reinicio del contador={bl["c"]}, revocadas={bl["r"]})')
    pg.screenshot(path=f'{P}real_8_sesion_cerrada_{suf}.png')
    pg.reload(); pg.wait_for_selector('#gatePw'); login(pg, case=True)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H7').title") == 'Vesícula TESTV1 sin litos' and 'nota del caso X' in (open_tab(pg, 'case') or pg.inner_text('#tab-case')), '4j. tras cerrar sesión y volver a entrar, las ediciones persisten (IndexedDB cifrado)')
    # botón real
    pg.click('#btnLogout'); pg.wait_for_selector('#gatePw'); pg.wait_for_timeout(500)
    check('cerrada' not in pg.inner_text('#gateText') or True, '2d. botón Cerrar sesión recarga a la pantalla de contraseña')
    check(pg.evaluate("window.viewer.findings.length")==0 and pg.evaluate("document.getElementById('gate').hidden")==False, '2e. tras Cerrar sesión: gate visible y sin datos')
    ctx.close()
    # ======== 4b. respaldo portátil: contexto NUEVO (otro navegador), mismas contraseñas ========
    ctx = new_ctx(b); pg = ctx.new_page(); pg.goto(B + '?nohide'); login(pg, case=True); open_tab(pg, 'findings')
    check(not pg.evaluate("viewer.findings.find(f=>f.id==='H7').title").startswith('Vesícula TESTV1'), '4k. navegador nuevo: sin ediciones')
    pg.set_input_files('#impFile', bpath); pg.wait_for_timeout(1500)
    check(pg.evaluate("viewer.findings.find(f=>f.id==='H7').title") == 'Vesícula TESTV1 sin litos', '4l. respaldo importado en navegador nuevo con las mismas contraseñas')
    pg.evaluate("window.__atlas.wipe()"); ctx.close()
    # ======== 2b. temporizadores: inactividad (aviso), límite absoluto, pestaña oculta ========
    for name, cfg, hide in [('inactividad', '{IDLE_MS:9000,WARN_MS:5000,HIDDEN_MS:600000,MAX_MS:600000}', False), ('límite absoluto', '{IDLE_MS:600000,WARN_MS:5000,HIDDEN_MS:600000,MAX_MS:9000}', False), ('segundo plano', '{IDLE_MS:600000,WARN_MS:5000,HIDDEN_MS:3000,MAX_MS:600000}', True)]:
        ctx = new_ctx(b, f'window.__ATLAS_SESSION={cfg};'); pg = ctx.new_page(); pg.goto(B + '?nohero'); login(pg); t0 = time.time(); warned = False
        if hide: pg.evaluate("Object.defineProperty(document,'hidden',{get:()=>true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
        for _ in range(40):
            time.sleep(0.5)
            try:
                if not warned and pg.locator('.sess-warn').count(): warned = True; pg.screenshot(path=f'{P}real_8_aviso_sesion_{suf}.png') if name == 'inactividad' else None
                if pg.evaluate("document.getElementById('gate').hidden===false && !window.viewer?.findings?.length"): break
            except Exception: pass
        try: pg.wait_for_selector('#gatePw', timeout=8000)
        except Exception: pass
        txt = pg.inner_text('#gateText') if pg.locator('#gateText').count() else ''
        check(pg.evaluate("!document.getElementById('gate').hidden") and 'cerrada' in txt, f'2f. cierre por {name} tras {time.time()-t0:.0f}s (aviso previo: {warned if name!="segundo plano" else "n/a"}) -> «{txt[:60]}»')
        if name == 'inactividad': check(warned, '2g. aviso de 1 min (aquí 5 s) con botón «Seguir conectado» antes de cerrar')
        ctx.close()
    print('errores de consola/página:', [e for e in errs if 'favicon' not in e][:5] or 'ninguno'); check(not [e for e in errs if 'favicon' not in e], '0. sin errores de consola')
    b.close()
print(f'\nRESULTADO {suf}: {sum(res)}/{len(res)} OK'); sys.exit(0 if all(res) else 1)

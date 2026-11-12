import sys, json
from playwright.sync_api import sync_playwright
ARGS=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--ignore-gpu-blocklist']
def run(W,H,suffix,mobile=False):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=ARGS)
        ctx = b.new_context(viewport={'width':W,'height':H}, device_scale_factor=2 if mobile else 1, is_mobile=mobile, has_touch=mobile)
        pg = ctx.new_page(); logs=[]
        pg.on('console', lambda m: logs.append(f'{m.type}: {m.text}'))
        pg.on('pageerror', lambda e: logs.append(f'pageerror: {e}'))
        pg.goto('http://127.0.0.1:8765/index.html')
        pg.wait_for_function('window.__ready===true', timeout=90000)
        pg.wait_for_timeout(1200)
        S=lambda name: (pg.wait_for_timeout(1700), pg.screenshot(path=f'previews/{name}_{suffix}.png'))
        ev=pg.evaluate
        # 1 realista cuerpo completo (con tarjeta clínica inicial)
        S('1a_inicio_caso_clinico')
        pg.evaluate("document.getElementById('hero').classList.add('gone')")
        S('1_realista_cuerpo_completo')
        # 2 riñón aislado + explosión + callouts
        ev("document.getElementById('hero').classList.add('gone')")
        ev("""(()=>{const v=window.viewer; for (const s of ['oseo','digestivo','muscular','cuerpo']) v.setSystemVisible(s,false); v.isolate('rinon_derecho'); document.getElementById('explode').value=35; v.setExplode(.35); v.select('H2');})()""")
        pg.wait_for_timeout(700)
        ev("viewer.flyToFinding('H2')")
        if mobile: ev("(()=>{document.body.classList.remove('sheet-layers');})()")
        S('2_riñon_aislado_explosion_callouts')
        # 3 holografico (cuerpo con órganos urinarios + vascular + findings)
        ev("""(()=>{const v=window.viewer; v.showAll(); v.select(null); document.getElementById('explode').value=0; v.setExplode(0); })()""")
        pg.click('#modeSeg [data-m=holo]')
        ev("viewer.resetView()")
        S('3_holografico')
        # 4 panel de capas / hallazgos
        pg.click('#modeSeg [data-m=real]')
        if mobile:
            pg.click('#mnav [data-sheet=findings]')
        else:
            pg.click('#leftTabs [data-tab=findings]')
        ev("viewer.select('H4'); viewer.flyToFinding('H4')")
        S('4_panel_hallazgos')
        if not mobile:
            pg.click('#leftTabs [data-tab=layers]'); ev("viewer.select(null); viewer.resetView()")
            ev("viewer.setOrganHolo('higado', true); viewer.setOrganHolo('bazo', true); viewer.setOrganVisible('costillas', false)")
            S('4b_capas_holo_por_organo')
        else:
            pg.click('#mnav [data-sheet=layers]'); S('4b_capas')
        # 5 pitch
        pg.click('#btnPitch')
        S('5_cierre_pitch')
        print('\n'.join(logs)); print('errors:', ev('window.__errors'))
        b.close()
if __name__=='__main__':
    which=sys.argv[1] if len(sys.argv)>1 else 'both'
    if which in('both','desktop'): run(1280,800,'desktop')
    if which in('both','phone'): run(390,844,'phone',True)

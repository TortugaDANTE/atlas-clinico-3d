import os, sys
from playwright.sync_api import sync_playwright
ARGS=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--ignore-gpu-blocklist']
PW=os.environ['AR_MEDICO_PASSWORD']
def run(W,H,suf,mobile=False):
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=ARGS)
        ctx=b.new_context(viewport={'width':W,'height':H},device_scale_factor=2 if mobile else 1,is_mobile=mobile,has_touch=mobile)
        pg=ctx.new_page(); logs=[]
        pg.on('console',lambda m: logs.append(f'{m.type}: {m.text}')); pg.on('pageerror',lambda e: logs.append(f'pageerror: {e}'))
        pg.goto('http://127.0.0.1:8765/index.html?caso=protegido&nohero')
        pg.wait_for_selector('#gatePw')
        pg.screenshot(path=f'previews/real_0_pantalla_contrasena_{suf}.png')
        # contraseña incorrecta primero
        pg.fill('#gatePw','incorrecta-xyz'); pg.click('#gateGo'); pg.wait_for_function("document.getElementById('gateMsg').classList.contains('err')",timeout=30000)
        print('mensaje con clave incorrecta:', pg.inner_text('#gateMsg'))
        pg.fill('#gatePw',PW); pg.click('#gateGo')
        pg.wait_for_function('window.__ready===true',timeout=180000); pg.wait_for_timeout(1500)
        S=lambda n:(pg.wait_for_timeout(1800),pg.screenshot(path=f'previews/real_{n}_{suf}.png'))
        ev=pg.evaluate
        S('1_realista_cuerpo_completo')
        ev("(()=>{const v=viewer; v.setSystemVisible('oseo',false); v.setSystemVisible('hallazgos',false); v.isolate('rinon_derecho'); document.getElementById('explode').value=30; v.setExplode(.3); v.select('H3');})()")
        pg.wait_for_timeout(600); ev("viewer.flyToFinding('H3')")
        S('2_rinon_derecho_aislado_callouts')
        ev("(()=>{const v=viewer; v.isolate(null); v.select(null); document.getElementById('explode').value=0; v.setExplode(0); v.setSystemVisible('oseo',false); v.setSystemVisible('hallazgos',false); viewer.resetView();})()")
        S('2b_rinones_ambos_callouts')
        ev("(()=>{const v=viewer; v.showAll(); v.select(null); v.setExplode(0); v.resetView();})()")
        pg.click('#modeSeg [data-m=holo]'); S('3_holografico')
        pg.click('#modeSeg [data-m=real]')
        if mobile: pg.click('#mnav [data-sheet=findings]')
        else: pg.click('#leftTabs [data-tab=findings]')
        ev("viewer.select('H5'); viewer.flyToFinding('H5')")
        S('4_hallazgos_y_cortes_reales')
        if not mobile:
            pg.click('#leftTabs [data-tab=case]'); S('4b_caso')
            pg.click('#sliceTabs [data-p=coronal]'); ev("syncSlice? 0:0") if False else None
            ev("viewer.select('H2'); viewer.flyToFinding('H2')"); pg.wait_for_timeout(300); pg.click('#sliceTabs [data-p=coronal]'); S('4c_corte_coronal')
        print('\n'.join(l for l in logs if 'password' not in l.lower())); print('errors:',ev('window.__errors'))
        b.close()
run(1280,800,'desktop')
if len(sys.argv)>1: run(390,844,'phone',True)

from playwright.sync_api import sync_playwright
ARGS=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox','--ignore-gpu-blocklist']
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=ARGS)
    pg = b.new_page(viewport={'width':1280,'height':800}); logs=[]
    pg.on('console', lambda m: logs.append(f'{m.type}: {m.text}')); pg.on('pageerror', lambda e: logs.append(f'pageerror: {e}'))
    pg.goto('http://127.0.0.1:8765/index.html?nohero'); pg.wait_for_function('window.__ready===true', timeout=90000); pg.wait_for_timeout(800)
    # recorrido guiado: 3 toques
    pg.click('#btnDemo'); pg.wait_for_timeout(300)
    pg.click('#coachNext'); pg.wait_for_timeout(500)
    st1 = pg.evaluate("[...viewer.organs.values()].filter(o=>viewer.organVisible(o)).map(o=>o.id)")
    pg.click('#coachNext'); pg.wait_for_timeout(2500)
    print('tras toque2 visibles:', st1)
    print('isolated:', pg.evaluate('viewer.isolated'), 'selected:', pg.evaluate('viewer.selected'))
    pg.screenshot(path='/tmp/demo3.png')
    pg.click('#coachNext'); pg.click('#btnShowAll')
    # picking de órgano por clic: proyectar centro del hígado
    pt = pg.evaluate("""(()=>{const o=viewer.organs.get('higado'); const v=o.center.clone().add(o.group.position); v.project(viewer.camera); const r=viewer.renderer.domElement.getBoundingClientRect(); return {x:r.left+(v.x+1)/2*r.width, y:r.top+(1-v.y)/2*r.height}})()""")
    print('clic en hígado', pt)
    pg.mouse.click(pt['x'], pt['y']); pg.wait_for_timeout(500)
    print('isolated tras clic:', pg.evaluate('viewer.isolated'))
    pg.mouse.click(660, 120)  # fondo
    pg.wait_for_timeout(300); print('isolated tras clic en fondo:', pg.evaluate('viewer.isolated'))
    # cortes
    for pl in ['coronal','sagital','axial']:
        pg.click(f'#sliceTabs [data-p={pl}]'); pg.wait_for_timeout(300)
    pg.check('#slicePlane'); pg.wait_for_timeout(300)
    print('plano 3D visible:', pg.evaluate('viewer.model.children.some(c=>c.type==="Group"&&c.scale.x>200&&c.visible)'))
    pg.click('#sliceTabs [data-p=coronal]'); pg.wait_for_timeout(300); pg.locator('#sliceCanvas').screenshot(path='/tmp/slice_cor.png')
    pg.click('#sliceTabs [data-p=sagital]'); pg.wait_for_timeout(300); pg.locator('#sliceCanvas').screenshot(path='/tmp/slice_sag.png')
    # AR: placement math sin dispositivo
    res = pg.evaluate("""(async()=>{
      const T = viewer.scene.constructor; const M4 = viewer.world.matrix.constructor; const V3=viewer.world.position.constructor;
      const hit = new M4().makeTranslation(0.2,-1.2,-1.5); // suelo, y=normal
      let anchorMade=false; const fake={createAnchor: async()=>{anchorMade=true; return {anchorSpace:{}, delete(){}}}};
      ar.v.world.scale.setScalar(ar.k);
      const r1 = await ar.place(hit, new V3(0,0,0), fake); viewer.scene.updateMatrixWorld(true);
      const p1 = new V3().setFromMatrixPosition(viewer.world.matrixWorld);
      const up1 = new V3(0,1,0).transformDirection(viewer.world.matrixWorld);
      const fwd1 = new V3(0,0,1).transformDirection(viewer.world.matrixWorld);
      // pared: normal +x horizontal (y de la pose apunta a +x)
      const wallHit = new M4().makeBasis(new V3(0,-1,0), new V3(1,0,0), new V3(0,0,1)).setPosition(-1.5,0,-1);
      ar.reposition(); const r2 = await ar.place(wallHit, new V3(0,0,0), null); viewer.scene.updateMatrixWorld(true);
      const p2 = new V3().setFromMatrixPosition(viewer.world.matrixWorld);
      const up2 = new V3(0,1,0).transformDirection(viewer.world.matrixWorld);
      const fwd2 = new V3(0,0,1).transformDirection(viewer.world.matrixWorld);
      ar.setScale(ar.k*1.5); ar.setSpin(0.7);
      return {r1, anchorMade, p1:p1.toArray(), up1:up1.toArray(), fwd1:fwd1.toArray(), r2, p2:p2.toArray(), up2:up2.toArray(), fwd2:fwd2.toArray(), k: ar.k};
    })()""")
    print(res)
    # fallback AR en escritorio
    pg.click('#btnAR'); pg.wait_for_timeout(2500)
    print('toast:', pg.evaluate("document.getElementById('toast').textContent"), '| model-viewer cargado:', pg.evaluate("!!customElements.get('model-viewer')"))
    print('\n'.join(logs)); print('errors:', pg.evaluate('window.__errors'))
    b.close()

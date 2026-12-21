import sys
sys.path.insert(0,'testlibs')
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1366,'height':768})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto('http://127.0.0.1:8765',wait_until='domcontentloaded')
    page.wait_for_selector('#nodes')
    assert page.is_disabled('#send')
    page.click('#myNode')
    assert 'PlutoSDR' in page.inner_text('#ownCard')
    assert 'PlutoSDR Nano + PC' in page.inner_text('#ownCard')
    page.keyboard.press('Escape')
    page.click('#settings')
    page.select_option('#language','en')
    page.wait_for_url('**/?lang=en')
    page.click('#settings')
    assert page.inner_text('#done')=='Done'
    assert page.get_attribute('#alt','placeholder')=='Not set'
    page.select_option('#language','ru')
    page.wait_for_url('**/?lang=ru')
    page.wait_for_selector('#myNode:not(:empty)')
    page.click('#theme')
    page.click('#settings')
    assert page.is_disabled('#announce')
    assert page.is_disabled('#position')
    assert not page.is_checked('#ok')
    assert page.is_visible('#txLog')
    page.click('#done')
    assert page.inner_text('#myNode')==page.evaluate('S.me.slice(-4).toUpperCase()')
    page.route('**/cmd',lambda route:route.fulfill(json={}))
    page.select_option('#group','@RU')
    assert page.is_hidden('#form')
    assert page.evaluate('map.getZoom()')==3
    page.select_option('#group','MediumFast')
    assert page.is_visible('#form')
    page.wait_for_timeout(500)
    page.evaluate("""()=>{window.fetch=()=>new Promise(()=>{});S.nodes={};S.nodes['!12345678']={id:'!12345678',short:'TEST',lat:56.838,lon:60.605,time:Date.now()/1000,role:'CLIENT',source:'SDR'};render()}""")
    page.locator('.pin').hover(timeout=3500)
    page.wait_for_selector('.card',timeout=3000)
    page.fill('#search','missing')
    assert not page.locator('.pin').count()
    page.fill('#search','TEST')
    assert page.locator('.pin').count()==1
    print(errors)
    assert not errors
    browser.close()

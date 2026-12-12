"""CSP sweep: serves the site with the real headers from vercel.json and walks through every feature,
failing on any Content-Security-Policy violation. Run: CHROMIUM_PATH=... python3 tests/csp.py"""
import json
from playwright.sync_api import sync_playwright
from _launch import launch_kwargs, IGNORE_SYNTHETIC_MOVE
from _common import *

BASE = start_server()
FIX = json.load(open(os.path.join(ROOT, 'tests/fixtures/graphql-real-snapshot-2026-10-10.json')))['data']['user']['contributionsCollection']['contributionCalendar']
LV = {'NONE': 0, 'FIRST_QUARTILE': 1, 'SECOND_QUARTILE': 2, 'THIRD_QUARTILE': 3, 'FOURTH_QUARTILE': 4}
CAL = {'username': 'x', 'total': FIX['totalContributions'], 'weeks': [[[d['date'], d['contributionCount'], LV[d['contributionLevel']]] for d in w['contributionDays']] for w in FIX['weeks']]}

with sync_playwright() as pw:
    b = pw.chromium.launch(**launch_kwargs())
    for w, h, touch in [(1440, 900, False), (390, 844, True)]:
        c = b.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch)
        install_csp_watch(c); c.add_init_script(IGNORE_SYNTHETIC_MOVE)
        p = c.new_page(); errs = []; consoles = []
        p.on('pageerror', lambda e: errs.append(str(e)))
        p.on('console', lambda m: consoles.append(m.text) if 'Content Security Policy' in m.text or 'Refused to' in m.text else None)
        p.route('**/api/github-contributions', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(CAL)))
        p.route('**/api/chat', lambda r: r.fulfill(status=404, body='no'))
        p.route('https://api.github.com/**', lambda r: r.fulfill(status=200, content_type='application/json', body='[]' if '/repos' in r.request.url else '{}'))
        p.route('https://formsubmit.co/**', lambda r: r.fulfill(status=200, content_type='application/json', body='{"success":"true"}', headers={'Access-Control-Allow-Origin': '*'}))
        p.goto(BASE + '/index.html', wait_until='load'); p.wait_for_timeout(600)
        H = p.evaluate('document.documentElement.scrollHeight')
        for y in range(0, H, 450):
            p.evaluate(f'window.scrollTo(0,{y})'); p.wait_for_timeout(50)
        p.wait_for_timeout(800)
        styled = p.evaluate("getComputedStyle(document.querySelector('.cert-grid')).display")   # sections.css loaded through the onload handler
        check(f'{w}px: sections.css still loads under the CSP (onload handler allowed by its hash)', styled in ('grid', 'flex'), styled)
        check(f'{w}px: GitHub calendar rendered from the API under the CSP', p.evaluate("document.querySelectorAll('.hm-cell[data-date]').length") > 50)
        p.evaluate("document.querySelector('#certificates').scrollIntoView()"); p.wait_for_timeout(500)
        p.locator('.cert-tile').nth(2).click(); p.wait_for_timeout(700)
        check(f'{w}px: certificate viewer opens its image under the CSP', p.evaluate("document.getElementById('cert-viewer').open && document.getElementById('cv-img').naturalWidth>0"))
        p.keyboard.press('Escape'); p.wait_for_timeout(200)
        p.evaluate("document.querySelector('#playground').scrollIntoView()"); p.wait_for_timeout(1500)
        check(f'{w}px: Sushi Bounce module loads and starts under the CSP', p.evaluate("!!document.querySelector('.sb canvas')"))
        p.evaluate("document.querySelector('#contact').scrollIntoView()"); p.wait_for_timeout(300)
        p.fill('#f-name', 'Sara'); p.fill('#f-email', 'sara@example.com'); p.fill('#f-message', 'Hello'); p.click('.f-btn'); p.wait_for_timeout(500)
        check(f'{w}px: contact form sends under the CSP (connect-src allows FormSubmit)', p.is_visible('.f-ok'))
        p.evaluate('window.scrollTo(0,0)'); p.wait_for_timeout(300)
        p.click('.n-chat'); p.wait_for_selector('#assistant[open]'); p.fill('#as-input', 'projects'); p.press('#as-input', 'Enter'); p.wait_for_timeout(2400)
        check(f'{w}px: assistant loads as a module and answers under the CSP', p.evaluate("document.querySelectorAll('#as-list .as-bot').length") >= 2)
        check(f'{w}px: zero CSP violations and zero script errors across the whole walk-through', not csp_violations(p) and not consoles and not errs, str(csp_violations(p)) + str(consoles[:2]) + str(errs[:2]))
        c.close()
    b.close()
finish()

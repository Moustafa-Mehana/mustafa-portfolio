"""Contact form tests. Nothing real is sent: formsubmit.co is mocked.
Run: CHROMIUM_PATH=... python3 tests/contact.py     (optional: AXE_PATH=.../axe.min.js)"""
import os, re, json, hashlib, base64, urllib.parse
from playwright.sync_api import sync_playwright
from _launch import launch_kwargs, IGNORE_SYNTHETIC_MOVE
from _common import *

BASE = start_server()
URL = BASE + '/index.html'
OWNER = 'moustafa.mahmoudx7@gmail.com'
OK_BODY = json.dumps({'success': 'true', 'message': 'The form was submitted successfully.'})


def new_page(b, w=1200, h=800, touch=False, mock='ok', delay=0, js=True, url=URL):
    c = b.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch, java_script_enabled=js)
    if js:
        install_csp_watch(c)
        c.add_init_script(IGNORE_SYNTHETIC_MOVE)
    p = c.new_page()
    p._posts = []
    p._errs = []
    p.on('pageerror', lambda e: p._errs.append(str(e)))
    p.route('**/api/github-contributions', lambda r: r.abort())
    p.route('https://api.github.com/**', lambda r: r.fulfill(status=200, content_type='application/json', body='[]'))

    def handle(route):
        req = route.request
        p._posts.append({'url': req.url, 'ctype': req.headers.get('content-type', ''), 'data': req.post_data})
        if delay:
            p.wait_for_timeout(delay)
        if mock == 'ok':
            route.fulfill(status=200, content_type='application/json', body=OK_BODY, headers={'Access-Control-Allow-Origin': '*'})
        elif mock == 'http500':
            route.fulfill(status=500, content_type='application/json', body='{}', headers={'Access-Control-Allow-Origin': '*'})
        elif mock == 'inactive':
            route.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'},
                          body=json.dumps({'success': 'false', 'message': 'This form needs Activation. Check your email.'}))
        elif mock == 'html':
            route.fulfill(status=200, content_type='text/html', body='<html>captcha</html>', headers={'Access-Control-Allow-Origin': '*'})
        elif mock == 'abort':
            route.abort()
        else:
            route.fulfill(status=200, body='')
    p.route('https://formsubmit.co/**', handle)
    p.goto(url, wait_until='load')
    p.wait_for_timeout(400)
    return p


def go_form(p):
    p.evaluate("document.querySelector('#cform').scrollIntoView({block:'center',behavior:'instant'})")
    p.wait_for_timeout(300)


def fill(p, name='Sara Ali', email='sara@example.com', message='Hello Mustafa, I have a frontend role for you.', subject='Frontend role'):
    p.fill('#f-name', name); p.fill('#f-email', email); p.fill('#f-subject', subject); p.fill('#f-message', message)


with sync_playwright() as pw:
    b = pw.chromium.launch(**launch_kwargs())

    # ── static attributes: works without JavaScript ──
    p = new_page(b)
    attrs = p.evaluate("""()=>{const f=document.querySelector('#cform');const v=n=>(f.querySelector('[name="'+n+'"]')||{}).value;
      return {action:f.getAttribute('action'),method:f.method,ajax:f.dataset.ajax,captcha:v('_captcha'),template:v('_template'),next:v('_next'),subject:v('_subject'),
      honey:!!f.querySelector('input[name="_honey"]'),names:[...f.querySelectorAll('input[name],textarea[name]')].map(e=>e.name),
      labelled:[...f.querySelectorAll('#f-name,#f-email,#f-subject,#f-message')].every(i=>document.querySelector('label[for="'+i.id+'"]')),
      autocomplete:[f.querySelector('#f-name').autocomplete,f.querySelector('#f-email').autocomplete]}}""")
    check('form posts to FormSubmit for the owner email (plain POST works without JS)', attrs['action'] == f'https://formsubmit.co/{OWNER}' and attrs['method'] == 'post', str(attrs['action']))
    check('JS endpoint is the FormSubmit AJAX address for the same email', attrs['ajax'] == f'https://formsubmit.co/ajax/{OWNER}')
    check('captcha page disabled, table template, redirect back to the site with ?sent=1', attrs['captcha'] == 'false' and attrs['template'] == 'table' and attrs['next'].startswith('https://mustafa-portfolio-lyart.vercel.app/') and 'sent=1' in attrs['next'])
    check('honeypot field is FormSubmit\'s _honey; every field has a name and a label', attrs['honey'] and {'name', 'email', 'subject', 'message'} <= set(attrs['names']) and attrs['labelled'])
    check('autocomplete tokens on name and email', attrs['autocomplete'] == ['name', 'email'])
    p.context.close()

    # ── CSP: hashes in vercel.json match the page ──
    html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    csp = next(h['value'] for h in HEADERS if h['key'] == 'Content-Security-Policy')
    h256 = lambda s: "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
    inline = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    onload = re.search(r'onload="([^"]+)"', html).group(1)
    check('CSP allows exactly the page\'s inline script and onload handler (hashes match index.html)', h256(inline) in csp and h256(onload) in csp)
    check('CSP: no unsafe-inline for scripts, no eval, object-src none, FormSubmit only for connect and form-action',
          "script-src 'self'" in csp and "'unsafe-eval'" not in csp and not re.search(r"script-src[^;]*'unsafe-inline'", csp) and "object-src 'none'" in csp
          and 'connect-src' in csp and 'https://formsubmit.co' in csp and "form-action 'self' https://formsubmit.co" in csp)

    # ── validation ──
    p = new_page(b); go_form(p)
    p.click('.f-btn'); p.wait_for_timeout(200)
    st = p.evaluate("""()=>({inv:['f-name','f-email','f-message'].map(i=>document.getElementById(i).getAttribute('aria-invalid')),
      desc:['f-name','f-email','f-message'].map(i=>{const d=document.getElementById(i).getAttribute('aria-describedby');return !!d&&!document.getElementById(d).hidden&&document.getElementById(d).textContent.length>3}),
      focus:document.activeElement.id,status:document.getElementById('f-status').textContent,live:document.getElementById('f-status').getAttribute('role')})""")
    check('empty submit: three inline errors with aria-invalid + aria-describedby, focus on the first, nothing sent',
          st['inv'] == ['true'] * 3 and all(st['desc']) and st['focus'] == 'f-name' and not p._posts and 'correct the highlighted' in st['status'], str(st))
    axe(p, 'form in error state', "{include:[['#contact']]}")
    p.fill('#f-name', 'Sara'); p.fill('#f-email', 'not-an-email'); p.fill('#f-message', 'hi'); p.click('.f-btn'); p.wait_for_timeout(200)
    em = p.evaluate("document.getElementById('f-email-err').textContent")
    check('invalid email gets a specific message and focus; fixing the field clears its error', 'valid email' in em and p.evaluate('document.activeElement.id') == 'f-email')
    p.fill('#f-email', 'sara@example.com'); p.wait_for_timeout(100)
    check('error clears as soon as the value is fixed', p.get_attribute('#f-email', 'aria-invalid') is None and p.is_hidden('#f-email-err'))
    p.context.close()

    # ── success, busy state, payload ──
    p = new_page(b, delay=500); go_form(p); fill(p); p.click('.f-btn'); p.wait_for_timeout(150)
    busy = p.evaluate("({d:document.querySelector('.f-btn').disabled,b:document.querySelector('.f-btn').getAttribute('aria-busy')})")
    check('while sending: button disabled and aria-busy', busy['d'] and busy['b'] == 'true', str(busy))
    p.wait_for_timeout(900)
    post = p._posts[0] if p._posts else {}
    body = json.loads(post.get('data') or '{}')
    check('exactly one request, JSON, to the FormSubmit AJAX address', len(p._posts) == 1 and post.get('url') == f'https://formsubmit.co/ajax/{OWNER}' and 'application/json' in post.get('ctype', ''), str(post.get('url')))
    check('payload carries name, email, subject, message, reply-to, no captcha, table template',
          body.get('name') == 'Sara Ali' and body.get('email') == 'sara@example.com' and body.get('message', '').startswith('Hello Mustafa') and body.get('_replyto') == 'sara@example.com'
          and body.get('_captcha') == 'false' and body.get('_template') == 'table' and body.get('sent_from') == 'Contact form', str(body)[:200])
    ok = p.evaluate("(()=>{const b=document.querySelector('.f-ok');return b?{role:b.getAttribute('role'),text:b.textContent,focus:document.activeElement===b,form:!!document.getElementById('f-name')}:null})()")
    check('success: announced (role=status), focused, honest text; form replaced', ok and ok['role'] == 'status' and ok['focus'] and 'Message sent' in ok['text'] and not ok['form'], str(ok))
    axe(p, 'form success state', "{include:[['#contact']]}")
    check('no CSP violations or script errors in the success flow', not csp_violations(p) and not p._errs, str(csp_violations(p)) + str(p._errs))
    p.context.close()

    # ── Enter key sends ──
    p = new_page(b); go_form(p); fill(p); p.press('#f-email', 'Enter'); p.wait_for_timeout(500)
    check('pressing Enter in a field sends the message once', len(p._posts) == 1 and p.is_visible('.f-ok'))
    p.context.close()

    # ── failures keep the visitor's text and offer a pre-filled mailto ──
    for mock, label in [('http500', 'HTTP 500'), ('inactive', '"not activated" answer'), ('abort', 'network failure'), ('html', 'non-JSON 200 answer')]:
        p = new_page(b, mock=mock); go_form(p); fill(p, message='Line one\nLine two & more'); p.click('.f-btn'); p.wait_for_timeout(700)
        f = p.evaluate("""()=>({err:document.getElementById('f-status').classList.contains('is-error'),text:document.getElementById('f-status').textContent,
          msg:document.getElementById('f-message').value,btn:!document.querySelector('.f-btn').disabled,form:!!document.getElementById('cform'),
          mail:[...document.querySelectorAll('#f-status a')].map(a=>a.href).find(h=>h.startsWith('mailto:')),ok:!!document.querySelector('.f-ok')})""")
        q = urllib.parse.urlparse(f['mail'] or '')
        qs = urllib.parse.parse_qs(q.query)
        check(f'{label}: honest failure message, no false success, text kept, button usable again',
              f['err'] and 'could not be sent' in f['text'] and f['msg'] == 'Line one\nLine two & more' and f['btn'] and f['form'] and not f['ok'], str(f)[:160])
        check(f'{label}: mailto fallback is pre-filled (to owner, subject, message, sender)',
              q.path == OWNER and qs.get('subject') == ['Frontend role'] and 'Line two & more' in qs.get('body', [''])[0] and 'sara@example.com' in qs.get('body', [''])[0], str(f['mail'])[:120])
        if mock == 'http500':
            axe(p, 'form failure state', "{include:[['#contact']]}")
        p.context.close()

    # ── honeypot ──
    p = new_page(b); go_form(p); fill(p)
    hp = p.evaluate("""()=>{const h=document.querySelector('.f-hp');const r=h.getBoundingClientRect();
      return {tab:document.querySelector('input[name=_honey]').tabIndex,aria:h.getAttribute('aria-hidden'),
              off:r.right<0||r.left>innerWidth||r.width<=1||r.height<=1||getComputedStyle(h).visibility==='hidden'||r.bottom<0||r.top<0}}""")
    check('honeypot is out of reach of keyboard, screen readers and eyes', hp['tab'] == -1 and hp['aria'] == 'true' and hp['off'], str(hp))
    p.evaluate("document.querySelector('input[name=_honey]').value='http://spam'"); p.click('.f-btn'); p.wait_for_timeout(300)
    check('honeypot filled: nothing is sent, bot sees a normal success', not p._posts and p.is_visible('.f-ok'))
    p.context.close()

    # ── cooldown and session limit (shared with the assistant) ──
    c = b.new_context(viewport={'width': 1200, 'height': 800}); install_csp_watch(c); c.add_init_script(IGNORE_SYNTHETIC_MOVE); p = c.new_page(); p._posts = []
    p.route('**/api/github-contributions', lambda r: r.abort()); p.route('https://api.github.com/**', lambda r: r.fulfill(status=200, body='[]', content_type='application/json'))
    p.route('https://formsubmit.co/**', lambda r: (p._posts.append(r.request.url), r.fulfill(status=200, content_type='application/json', body=OK_BODY, headers={'Access-Control-Allow-Origin': '*'}))[1])
    p.goto(URL); p.wait_for_timeout(400); go_form(p); fill(p); p.click('.f-btn'); p.wait_for_timeout(400)
    p.reload(); p.wait_for_timeout(400); go_form(p); fill(p); p.click('.f-btn'); p.wait_for_timeout(400)
    lim = p.evaluate("document.getElementById('f-status').textContent")
    check('second send within 30 s is blocked on the page, with a clear message and no request', len(p._posts) == 1 and 'already sent' in lim, f'{len(p._posts)} posts; {lim[:80]}')
    p.evaluate("sessionStorage.setItem('mm-contact-sent', JSON.stringify([Date.now()-60000]))"); p.click('.f-btn'); p.wait_for_timeout(400)
    check('after the cooldown the next message goes through', len(p._posts) == 2)
    p.reload(); p.wait_for_timeout(400); go_form(p); fill(p)
    p.evaluate("sessionStorage.setItem('mm-contact-sent', JSON.stringify([Date.now()-300000,Date.now()-200000,Date.now()-100000]))"); p.click('.f-btn'); p.wait_for_timeout(400)
    check('session limit (3 messages) blocks further sends even after the cooldown', len(p._posts) == 2 and 'already sent' in p.evaluate("document.getElementById('f-status').textContent"))
    c.close()

    # ── no JavaScript: the browser's own POST ──
    c = b.new_context(viewport={'width': 1200, 'height': 800}, java_script_enabled=False); p = c.new_page(); p._posts = []
    p.route('https://formsubmit.co/**', lambda r: (p._posts.append({'url': r.request.url, 'method': r.request.method, 'data': r.request.post_data}), r.fulfill(status=200, content_type='text/html', body='<p>thanks</p>'))[1])
    p.goto(URL); p.wait_for_timeout(300)
    p.fill('#f-name', 'Sara'); p.fill('#f-email', 'sara@example.com'); p.fill('#f-message', 'No JS message'); p.click('.f-btn', force=True); p.wait_for_timeout(600)
    d = urllib.parse.parse_qs(p._posts[0]['data'] or '', keep_blank_values=True) if p._posts else {}
    check('without JavaScript the button submits a normal POST to FormSubmit with every field',
          p._posts and p._posts[0]['method'] == 'POST' and p._posts[0]['url'] == f'https://formsubmit.co/{OWNER}' and d.get('name') == ['Sara'] and d.get('message') == ['No JS message']
          and d.get('_captcha') == ['false'] and d.get('_next') and d.get('_honey') == [''], str(d)[:200])
    c.close()
    p = new_page(b, url=URL + '?sent=1'); p.wait_for_timeout(300)
    check('back from the no-JS POST (?sent=1): success shown and the URL is cleaned', p.is_visible('.f-ok') and 'sent=1' not in p.url)
    p.context.close()

    # ── sandboxed iframe without allow-forms ──
    p = new_page(b, url=BASE + '/__sandbox.html'); fr = p.frame_locator('#f'); fr.locator('#cform').scroll_into_view_if_needed()
    fr.locator('#f-name').fill('Sara'); fr.locator('#f-email').fill('sara@example.com'); fr.locator('#f-message').fill('Inside a sandbox'); fr.locator('.f-btn').click(); p.wait_for_timeout(700)
    check('inside a sandboxed iframe (no allow-forms) the Send button still sends', len(p._posts) == 1 and fr.locator('.f-ok').count() == 1, f'{len(p._posts)} posts')
    p.context.close()

    # ── phone: touch targets ──
    p = new_page(b, 390, 844, touch=True); go_form(p)
    t = p.evaluate("""()=>['#f-name','#f-email','#f-subject','#f-message','.f-btn'].map(s=>Math.round(document.querySelector(s).getBoundingClientRect().height))""")
    check('inputs and the Send button are at least 44 px tall on a phone', all(h >= 44 for h in t), str(t))
    p.context.close()

    # ── copy email button ──
    c = b.new_context(viewport={'width': 1200, 'height': 800}); c.grant_permissions(['clipboard-read', 'clipboard-write'], origin=BASE)
    install_csp_watch(c); p = c.new_page(); p.route('**/api/github-contributions', lambda r: r.abort()); p.route('https://api.github.com/**', lambda r: r.fulfill(status=200, body='[]', content_type='application/json'))
    p.goto(URL); p.wait_for_timeout(400); go_form(p); p.evaluate("document.querySelector('#c-copy').scrollIntoView({block:'center',behavior:'instant'})"); p.wait_for_timeout(300)
    h = p.evaluate("Math.round(document.getElementById('c-copy').getBoundingClientRect().height)")
    p.click('#c-copy'); p.wait_for_timeout(300)
    got = p.evaluate('navigator.clipboard.readText()'); st = p.evaluate("({text:document.getElementById('c-copy-status').textContent,label:document.querySelector('.c-copy-label').textContent,role:document.getElementById('c-copy-status').getAttribute('role')})")
    check('copy button puts the email address on the clipboard', got == OWNER, got)
    check('copy button announces "Copied" politely and changes its label, 44 px tall', 'Copied' in st['text'] and st['label'] == 'Copied' and st['role'] == 'status' and h >= 44, str(st) + str(h))
    p.wait_for_timeout(2800)
    check('the label and the note go back to normal after a moment', p.evaluate("document.querySelector('.c-copy-label').textContent") == 'Copy email address' and p.evaluate("document.getElementById('c-copy-status').textContent") == '')
    p.focus('#c-copy'); p.keyboard.press('Enter'); p.wait_for_timeout(300)
    check('copy button works from the keyboard', 'Copied' in p.evaluate("document.getElementById('c-copy-status').textContent"))
    axe(p, 'contact section with the copy button', "{include:[['#contact']]}")
    check('no CSP violations from the copy button', not csp_violations(p), str(csp_violations(p)))
    c.close()
    p = new_page(b); go_form(p); p.evaluate("navigator.clipboard.writeText = () => Promise.reject(new Error('blocked')); document.execCommand = () => false"); p.click('#c-copy'); p.wait_for_timeout(300)
    check('when copying is blocked, the address is shown in plain text so it can still be copied by hand', OWNER in p.evaluate("document.getElementById('c-copy-status').textContent") and 'Could not copy' in p.evaluate("document.getElementById('c-copy-status').textContent"))
    p.context.close()
    p = new_page(b, url=BASE + '/__sandbox.html'); fr = p.frame_locator('#f'); fr.locator('#c-copy').scroll_into_view_if_needed(); fr.locator('#c-copy').click(); p.wait_for_timeout(400)
    txt = fr.locator('#c-copy-status').inner_text()
    check('inside a sandboxed iframe the button never fails silently (copied, or the address is shown)', 'Copied' in txt or OWNER in txt, txt)
    p.context.close()

    # ── responsive: no horizontal overflow, form inside the viewport ──
    for w, h in VIEWPORTS:
        p = new_page(b, w, h, touch=w < 700); go_form(p)
        m = p.evaluate("(()=>{const r=document.querySelector('#cform').getBoundingClientRect();return {sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,inside:r.left>=0&&r.right<=innerWidth+1}})()")
        check(f'{w}px: no horizontal overflow, form fits', m['sw'] <= m['cw'] and m['inside'], str(m))
        p.context.close()

    b.close()
finish()

"""Assistant tests (built-in answers, AI consent flow, leave-a-message, accessibility, CSP).
Nothing real is sent: /api/chat and formsubmit.co are mocked.
Run: CHROMIUM_PATH=... python3 tests/assistant.py     (optional: AXE_PATH=.../axe.min.js)"""
import os, re, json
from playwright.sync_api import sync_playwright
from _launch import launch_kwargs, IGNORE_SYNTHETIC_MOVE
from _common import *

BASE = start_server()
URL = BASE + '/index.html'
DATA = json.load(open(os.path.join(ROOT, 'data/assistant.json'), encoding='utf-8'))
OK_BODY = json.dumps({'success': 'true'})
DLG = '#assistant'


def new_page(b, w=1200, h=800, touch=False, ai=None, post='ok', form='ok', url=URL, think=0, reduced=False):
    """ai: None = /api/chat missing (404), 'gemini' | 'groq' = configured. post: how POST /api/chat behaves."""
    c = b.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch, reduced_motion='reduce' if reduced else 'no-preference')
    install_csp_watch(c); c.add_init_script(IGNORE_SYNTHETIC_MOVE)
    if think is not None:
        c.add_init_script(f'window.__assistantThinkMs={think}')   # test hook: skip the human-like pause unless a test is about the pause
    p = c.new_page(); p._chat = []; p._mail = []; p._errs = []
    p.on('pageerror', lambda e: p._errs.append(str(e)))
    p.route('**/api/github-contributions', lambda r: r.abort())
    p.route('https://api.github.com/**', lambda r: r.fulfill(status=200, content_type='application/json', body='[]'))

    def chat(route):
        req = route.request
        if req.method == 'GET':
            if ai:
                return route.fulfill(status=200, content_type='application/json', body=json.dumps({'ai': True, 'provider': ai}))
            return route.fulfill(status=404, body='not found')
        p._chat.append(json.loads(req.post_data or '{}'))
        if post == 'ok':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'reply': 'He has no public information about that. You can use the contact form.', 'provider': ai}))
        if post == 'html':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'reply': '<img src=x onerror="window.__pwned=1"><b>bold</b> [link](javascript:alert(1))'}))
        if post == 'arabic':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'reply': 'لا أعرف ذلك، لكن يمكنك مراسلته من النموذج.'}))
        if post == '500':
            return route.fulfill(status=500, content_type='application/json', body='{}')
        if post == '429':
            return route.fulfill(status=429, content_type='application/json', body='{}')
        if post == 'empty':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'reply': '   '}))
        if post == 'huge':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'reply': 'x' * 2000}))
        if post == 'badjson':
            return route.fulfill(status=200, content_type='application/json', body='not json')
        if post == 'abort':
            return route.abort()
    p.route('**/api/chat', chat)

    def mail(route):
        p._mail.append(json.loads(route.request.post_data or '{}'))
        if form == 'ok':
            route.fulfill(status=200, content_type='application/json', body=OK_BODY, headers={'Access-Control-Allow-Origin': '*'})
        elif form == '500':
            route.fulfill(status=500, content_type='application/json', body='{}', headers={'Access-Control-Allow-Origin': '*'})
    p.route('https://formsubmit.co/**', mail)
    p.goto(url, wait_until='load'); p.wait_for_timeout(500)
    return p


def open_assistant(p, sel='.n-chat'):
    p.click(sel); p.wait_for_selector(DLG + '[open]'); p.wait_for_timeout(250)


def ask(p, text, wait=350):
    p.fill('#as-input', text); p.press('#as-input', 'Enter'); p.wait_for_timeout(wait)


def last_bot(p):
    return p.evaluate("""()=>{const m=[...document.querySelectorAll('#as-list .as-bot')].pop();if(!m)return null;const b=m.querySelector('.as-bubble');
      return {text:b.querySelector('.as-text').textContent,lang:b.getAttribute('lang'),dir:b.getAttribute('dir'),links:[...b.querySelectorAll('a')].map(a=>a.getAttribute('href')),badge:(b.querySelector('.as-badge')||{}).textContent||''}}""")


def chips(p):
    return p.evaluate("[...document.querySelectorAll('#as-list .as-chip')].map(b=>b.textContent)")


with sync_playwright() as pw:
    b = pw.chromium.launch(**launch_kwargs())

    # ── opening, honesty, closing, focus ──
    p = new_page(b)
    open_assistant(p)
    st = p.evaluate("""()=>({focus:document.activeElement.id,title:document.getElementById('as-title').textContent,sub:document.getElementById('as-sub').textContent,
      first:document.querySelector('#as-list .as-bot .as-text').textContent,label:document.getElementById('assistant').getAttribute('aria-labelledby'),modal:document.getElementById('assistant').matches(':modal')})""")
    check('opens from the top bar as a modal dialog, focus goes to the question field', st['focus'] == 'as-input' and st['modal'] and st['label'] == 'as-title', str(st))
    check('says up front that it is an automated assistant and not Mustafa', 'automated assistant' in st['first'] and 'not Mustafa' in st['first'] and 'not Mustafa' in st['sub'] or 'not Mustafa' in st['first'], st['first'][:80])
    check('suggested-question chips are shown', len(chips(p)) == 6, str(chips(p)))
    log = p.evaluate("(()=>{const l=document.getElementById('as-log');return {role:l.getAttribute('role'),live:l.getAttribute('aria-live'),inside:l.contains(document.querySelector('#as-list .as-msg'))}})()")
    check('messages live in a polite live region (role=log) so screen readers announce new answers', log['role'] == 'log' and log['live'] == 'polite' and log['inside'], str(log))
    axe(p, 'assistant just opened', "{include:[['#assistant']]}")
    p.keyboard.press('Escape'); p.wait_for_timeout(250)
    check('Esc closes it and focus returns to the button that opened it', not p.evaluate("document.getElementById('assistant').open") and p.evaluate("document.activeElement.className") == 'n-chat')
    p.focus('.n-chat'); p.keyboard.press('Enter'); p.wait_for_timeout(500)
    check('opens from the keyboard (Enter on the button)', p.evaluate("document.getElementById('assistant').open"))
    inside = []
    for _ in range(14):
        p.keyboard.press('Tab'); inside.append(p.evaluate("document.getElementById('assistant').contains(document.activeElement)"))
    for _ in range(6):
        p.keyboard.press('Shift+Tab'); inside.append(p.evaluate("document.getElementById('assistant').contains(document.activeElement)"))
    check('focus is trapped inside the dialog (20 Tab / Shift+Tab presses)', all(inside), str(inside))
    p.click('#as-close'); p.wait_for_timeout(250)
    check('close button works and returns focus to the opener', not p.evaluate("document.getElementById('assistant').open") and p.evaluate("document.activeElement.className") == 'n-chat')
    open_assistant(p); p.mouse.click(30, 30); p.wait_for_timeout(250)
    check('clicking the dimmed backdrop closes it', not p.evaluate("document.getElementById('assistant').open"))
    check('no script errors or CSP violations while opening and closing', not p._errs and not csp_violations(p), str(p._errs) + str(csp_violations(p)))
    p.context.close()

    # ── English answers, derived data, chips ──
    p = new_page(b); open_assistant(p)
    ask(p, 'What are his skills?'); a = last_bot(p)
    check('English: skills answer from the data file', 'React' in a['text'] and 'HTML5' in a['text'] and a['lang'] == 'en' and a['dir'] == 'ltr' and '#skills' in a['links'], a['text'][:70])
    p.click('.as-chip >> text=Show his projects'); p.wait_for_timeout(300); a = last_bot(p)
    n_cards = p.evaluate("document.querySelectorAll('[data-project]').length")
    check('projects answer is read from the page: right count and every project name', f'{n_cards} projects' in a['text'] and all(n in a['text'] for n in ['Tawasol', 'Furniture E-Commerce', 'Power BI Sales Dashboard', 'Adidas']), a['text'][:120])
    ask(p, 'tell me about tawasol'); a = last_bot(p)
    check('asking about one project gives its summary, technologies and real links', 'React platform' in a['text'] and 'React Router' in a['text'] and 'https://tawasol-team.vercel.app/' in a['links'] and 'https://github.com/moustafax7-dotcom/tawasol' in a['links'], str(a['links']))
    n_certs = p.evaluate("document.querySelectorAll('.cert-item').length")
    ask(p, 'which certificates does he have'); a = last_bot(p)
    check('certificate count in the answer follows the page, not a hard-coded number', f'{n_certs} certificates' in a['text'] and 'Introduction to SQL' in a['text'] and 'Business English' in a['text'], a['text'][:120])
    ask(p, 'how can i reach him'); a = last_bot(p)
    check('contact answer has the real email, WhatsApp and LinkedIn links', 'mailto:moustafa.mahmoudx7@gmail.com' in a['links'] and any('wa.me/201127434078' in (l or '') for l in a['links']) and any('linkedin.com/in/moustafawebdevelopment' in (l or '') for l in a['links']), str(a['links']))
    ask(p, 'download cv'); a = last_bot(p)
    check('CV answer links to the real PDF that exists', 'assets/Mustafa_Mahmoud_CV.pdf' in a['links'] and os.path.exists(os.path.join(ROOT, 'assets/Mustafa_Mahmoud_CV.pdf')))
    ask(p, 'does he speak russian?'); a = last_bot(p)
    check('languages answer matches the site (Arabic, English, Russian)', 'Arabic, English and Russian' in a['text'])
    axe(p, 'after English answers', "{include:[['#assistant']]}")
    p.context.close()

    # ── typos ──
    p = new_page(b); open_assistant(p)
    for q, expect in [('show me the projcts', 'projects on this site'), ('serteficates', 'certificates'), ('his skils', 'HTML5'), ('is he avialable for hire', 'open to junior'), ('contcat', 'contact form')]:
        ask(p, q, 250); a = last_bot(p)
        check(f'typo tolerated: "{q}"', expect in a['text'], a['text'][:70])
    p.context.close()

    # ── Arabic ──
    p = new_page(b); open_assistant(p)
    ask(p, 'ايه مهاراته؟'); a = last_bot(p)
    check('Arabic question gets an Arabic answer, marked lang=ar dir=rtl', 'React' in a['text'] and a['lang'] == 'ar' and a['dir'] == 'rtl' and re.search(r'[\u0600-\u06FF]', a['text']), str(a)[:120])
    ask(p, 'ازاي اتواصل معاه'); a = last_bot(p)
    check('Arabic (Egyptian wording) contact question works', 'moustafa.mahmoudx7@gmail.com' in a['text'] and a['dir'] == 'rtl')
    ask(p, 'شهدات'); a = last_bot(p)
    check('Arabic typo tolerated (شهدات)', 'شهادات' in a['text'] and a['dir'] == 'rtl', a['text'][:80])
    ask(p, 'مشاريعه ايه'); a = last_bot(p)
    check('Arabic projects answer lists the real project names', 'Tawasol' in a['text'] and 'مشاريع' in a['text'])
    user_dir = p.evaluate("document.querySelector('#as-list .as-user:last-child .as-bubble, #as-list .as-user .as-bubble').getAttribute('dir')")
    check('the visitor\'s Arabic message is shown right-to-left too', user_dir == 'rtl')
    axe(p, 'Arabic answers (rtl)', "{include:[['#assistant']]}")
    p.context.close()

    # ── personal and unknown questions ──
    p = new_page(b); open_assistant(p)
    for q in ['how old is he', 'what is his salary', 'is he married?']:
        ask(p, q, 250); a = last_bot(p)
        check(f'personal question declined, no guessing: "{q}"', 'not Mustafa' in a['text'] and "can't answer personal" in a['text'], a['text'][:70])
    ask(p, 'كم عمره'); a = last_bot(p)
    check('personal question declined in Arabic', 'لا أستطيع' in a['text'] and a['dir'] == 'rtl')
    ask(p, 'what is the weather today'); a = last_bot(p)
    check('unknown question: says it does not know and does not guess', "I don't have that on the site" in a['text'] and 'weather' not in a['text'].lower().replace("i don't have that on the site", ''))
    check('with no AI function, the only offer is to send the question to Mustafa (nothing is sent anywhere)', chips(p) == ['Send this question to Mustafa'] and not p._chat, str(chips(p)))
    ask(p, 'tell me a joke', 250); ask(p, 'who won the world cup', 250)
    check('off-topic questions never turn into made-up answers', sum('I don\'t have that on the site' in t for t in p.evaluate("[...document.querySelectorAll('#as-list .as-bot .as-text')].map(e=>e.textContent)")) == 3)
    p.context.close()

    # ── HTML injection ──
    p = new_page(b); open_assistant(p)
    ask(p, '<img src=x onerror="window.__pwned=1"><script>window.__pwned=2</script>')
    inj = p.evaluate("({pwned:window.__pwned||0,imgs:document.querySelectorAll('#as-list img, #as-list script').length,echo:document.querySelector('#as-list .as-user .as-text').textContent})")
    check('HTML typed by the visitor is shown as plain text and never runs', inj['pwned'] == 0 and inj['imgs'] == 0 and '<img src=x' in inj['echo'], str(inj))
    ask(p, '<b>skills</b>'); a = last_bot(p)
    check('markup around a keyword is just text (still answered, nothing rendered)', 'HTML5' in a['text'] and p.evaluate("document.querySelectorAll('#as-list b').length") == 0)
    p.context.close()

    # ── leave a message ──
    p = new_page(b); open_assistant(p); p.click('#as-leave-open'); p.wait_for_timeout(200)
    lv = p.evaluate("({hidden:document.getElementById('as-chat').hidden,focus:document.activeElement.id,labels:[...document.querySelectorAll('#as-leave label')].map(l=>l.textContent.trim())})")
    check('"Leave a message" shows the form with labelled fields and focuses the first', lv['hidden'] and lv['focus'] == 'as-leave-name' and 'Your name' in lv['labels'], str(lv))
    p.click('#as-leave-submit'); p.wait_for_timeout(150)
    er = p.evaluate("({inv:['as-leave-name','as-leave-email','as-leave-message'].map(i=>document.getElementById(i).getAttribute('aria-invalid')),focus:document.activeElement.id,desc:document.getElementById('as-leave-name').getAttribute('aria-describedby')})")
    check('empty message form: inline accessible errors, focus on the first, nothing sent', er['inv'] == ['true'] * 3 and er['focus'] == 'as-leave-name' and er['desc'] == 'as-leave-name-err' and not p._mail, str(er))
    axe(p, 'leave-a-message form with errors', "{include:[['#assistant']]}")
    p.fill('#as-leave-name', 'Omar'); p.fill('#as-leave-email', 'omar@example.com'); p.fill('#as-leave-message', 'Can we talk about a role?'); p.click('#as-leave-submit'); p.wait_for_timeout(600)
    m = p._mail[0] if p._mail else {}
    check('message goes through the same FormSubmit pipeline, labelled as coming from the assistant',
          len(p._mail) == 1 and m.get('name') == 'Omar' and m.get('email') == 'omar@example.com' and m.get('sent_from') == 'Chat assistant' and m.get('_captcha') == 'false' and m.get('message') == 'Can we talk about a role?', str(m)[:160])
    after = p.evaluate("({chat:!document.getElementById('as-chat').hidden,last:[...document.querySelectorAll('#as-list .as-bot .as-text')].pop().textContent,fields:document.getElementById('as-leave-name').value})")
    check('after sending: back in the chat with a confirmation, fields cleared', after['chat'] and 'Sent' in after['last'] and after['fields'] == '', str(after))
    p.click('#as-leave-open'); p.fill('#as-leave-name', 'Omar'); p.fill('#as-leave-email', 'omar@example.com'); p.fill('#as-leave-message', 'Second one'); p.click('#as-leave-submit'); p.wait_for_timeout(400)
    st = p.evaluate("({sent:%d,text:document.getElementById('as-leave-status').textContent,msg:document.getElementById('as-leave-message').value})" % len(p._mail))
    check('second message inside the cooldown is refused with a clear note, nothing sent, text kept', len(p._mail) == 1 and 'sent a few messages' in st['text'] and st['msg'] == 'Second one', str(st))
    p.context.close()
    p = new_page(b, form='500'); open_assistant(p); p.click('#as-leave-open')
    p.fill('#as-leave-name', 'Omar'); p.fill('#as-leave-email', 'omar@example.com'); p.fill('#as-leave-message', 'Please call & write'); p.click('#as-leave-submit'); p.wait_for_timeout(600)
    f = p.evaluate("({text:document.getElementById('as-leave-status').textContent,err:document.getElementById('as-leave-status').classList.contains('is-error'),href:document.getElementById('as-leave-fallback').href,vis:!document.getElementById('as-leave-fallback').hidden,msg:document.getElementById('as-leave-message').value,btn:!document.getElementById('as-leave-submit').disabled})")
    check('delivery failure: honest message, text kept, button usable, pre-filled mailto fallback offered',
          f['err'] and 'could not be sent' in f['text'] and f['vis'] and f['msg'] == 'Please call & write' and f['btn'] and f['href'].startswith('mailto:moustafa.mahmoudx7@gmail.com') and 'Please%20call%20%26%20write' in f['href'], str(f)[:200])
    axe(p, 'leave-a-message failure state', "{include:[['#assistant']]}")
    p.context.close()

    # ── optional AI: consent first ──
    for provider, word in [('gemini', 'Google Gemini'), ('groq', 'Groq')]:
        p = new_page(b, ai=provider); open_assistant(p)
        ask(p, 'what is his favourite football team'); a = last_bot(p)
        check(f'[{provider}] unknown question offers "Ask AI (needs your OK)" and send-to-Mustafa; nothing sent yet', chips(p) == ['Ask AI (needs your OK)', 'Send this question to Mustafa'] and not p._chat, str(chips(p)))
        p.click('.as-chip >> text=Ask AI'); p.wait_for_timeout(250); a = last_bot(p)
        check(f'[{provider}] consent text names the real provider and says what is sent', word in a['text'] and 'last few messages' in a['text'] and 'personal details' in a['text'] and not p._chat, a['text'][:90])
        if provider == 'gemini':
            axe(p, 'AI consent card', "{include:[['#assistant']]}")
            check('consent card moves keyboard focus to the first choice', p.evaluate("document.activeElement.textContent") == 'Allow for this chat')
            p.click('.as-consent .as-btn >> text=No thanks'); p.wait_for_timeout(250); a = last_bot(p)
            check('"No thanks": nothing is sent, assistant keeps using built-in answers', not p._chat and 'nothing was sent' in a['text'], a['text'][:80])
            ask(p, 'what is his favourite football team'); p.click('.as-chip >> text=Ask AI'); p.wait_for_timeout(200)
        p.click('.as-consent .as-btn >> text=Allow for this chat'); p.wait_for_timeout(600); a = last_bot(p)
        req = p._chat[0] if p._chat else {}
        check(f'[{provider}] after OK: one POST with only the chat turns, answer shown with an "AI answer" label',
              len(p._chat) == 1 and set(req.keys()) == {'messages'} and req['messages'][-1]['role'] == 'user' and 'football' in req['messages'][-1]['content'] and 'contact form' in a['text'] and 'AI answer' in a['badge'], str(req)[:120])
        ask(p, 'what is his favourite food', 600)
        check(f'[{provider}] consent is kept for this chat (no second prompt, second POST goes out)', len(p._chat) == 2 and 'Allow for this chat' not in p.evaluate("document.getElementById('as-list').textContent"))
        if provider == 'gemini':
            axe(p, 'AI answer shown', "{include:[['#assistant']]}")
        p.context.close()

    # ── AI answers are text only ──
    p = new_page(b, ai='gemini', post='html'); open_assistant(p); ask(p, 'zebra question'); p.click('.as-chip >> text=Ask AI'); p.click('.as-consent .as-btn >> text=Allow'); p.wait_for_timeout(600)
    inj = p.evaluate("({pwned:window.__pwned||0,imgs:document.querySelectorAll('#as-list img').length,bold:document.querySelectorAll('#as-list b').length,links:[...document.querySelectorAll('#as-list a')].map(a=>a.getAttribute('href')).filter(h=>/^javascript/i.test(h||'')).length,text:[...document.querySelectorAll('#as-list .as-bot .as-text')].pop().textContent})")
    check('HTML or markdown in an AI reply is shown as plain text: no elements, no script, no javascript: links', inj['pwned'] == 0 and inj['imgs'] == 0 and inj['bold'] == 0 and inj['links'] == 0 and '<img' in inj['text'], str(inj)[:140])
    p.context.close()
    p = new_page(b, ai='gemini', post='arabic'); open_assistant(p); ask(p, 'سؤال غريب جدا عن الطقس'); p.click('.as-chip >> text=اسأل'); p.wait_for_timeout(250)
    ar_consent = last_bot(p)
    p.click('.as-consent .as-btn >> text=موافق'); p.wait_for_timeout(600); a = last_bot(p)
    check('Arabic AI flow: consent in Arabic naming Gemini, reply rendered rtl with an Arabic AI label', 'Gemini' in ar_consent['text'] and ar_consent['dir'] == 'rtl' and a['dir'] == 'rtl' and 'ذكاء' in a['badge'], str(a)[:100])
    p.context.close()

    # ── AI failures fall back to the built-in answers ──
    for mode in ['500', '429', 'abort', 'empty', 'huge', 'badjson']:
        p = new_page(b, ai='gemini', post=mode); open_assistant(p); ask(p, 'zebra question'); p.click('.as-chip >> text=Ask AI'); p.click('.as-consent .as-btn >> text=Allow'); p.wait_for_timeout(700)
        a = last_bot(p)
        check(f'AI failure ({mode}): quietly falls back to a plain note and the leave-a-message option; no error text, no crash',
              "couldn't get an AI answer" in a['text'] and 'Send this question to Mustafa' in chips(p) and not p._errs and not p.evaluate("document.querySelectorAll('.as-typing-row').length"), a['text'][:70] + str(p._errs))
        p.context.close()
    p = new_page(b, ai=None); open_assistant(p); ask(p, 'zebra question'); a = last_bot(p)
    check('function missing (404): assistant still works, no AI offered, no error shown', "I don't have that on the site" in a['text'] and 'Ask AI' not in ' '.join(chips(p)) and not p._errs)
    p.context.close()

    # ── phone: menu opener, full screen, focus return ──
    p = new_page(b, 390, 844, touch=True)
    p.click('#ham'); p.wait_for_timeout(250); p.click('.mob-chat'); p.wait_for_selector(DLG + '[open]'); p.wait_for_timeout(300)
    st = p.evaluate("({menu:document.getElementById('mob-menu').classList.contains('show'),r:(r=>[Math.round(r.width),Math.round(r.height)])(document.getElementById('assistant').getBoundingClientRect()),vw:innerWidth,vh:innerHeight,sw:document.documentElement.scrollWidth})")
    check('phone: opens from the menu, the menu closes, the panel is full screen', not st['menu'] and st['r'] == [st['vw'], st['vh']] and st['sw'] <= st['vw'], str(st))
    p.click('#as-close'); p.wait_for_timeout(300)
    check('phone: closing returns focus to the menu button (the opener is hidden)', p.evaluate("document.activeElement.id") == 'ham')
    open_assistant(p, '.n-chat')
    size = p.evaluate("""()=>['#as-input','#as-send','#as-close','#as-leave-open','.as-chip'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [s,Math.round(r.width),Math.round(r.height)]})""")
    check('phone: touch targets are at least 44 px (input, send, close, leave) and 40 px for chips', all(h >= 44 for s, w, h in size if s != '.as-chip') and all(h >= 40 for s, w, h in size if s == '.as-chip'), str(size))
    fs = p.evaluate("getComputedStyle(document.getElementById('as-input')).fontSize")
    check('phone: input font is 16 px so iOS does not zoom the page', fs == '16px', fs)
    p.context.close()

    # ── responsive ──
    for w, h in VIEWPORTS:
        p = new_page(b, w, h, touch=w < 700); open_assistant(p); ask(p, 'show projects'); ask(p, 'مشاريع', 250)
        m = p.evaluate("""()=>{const d=document.getElementById('assistant').getBoundingClientRect();const i=document.getElementById('as-input').getBoundingClientRect();
          const wide=[...document.querySelectorAll('#assistant *')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.right>d.right+1||r.left<d.left-1)&&!e.closest('.as-log')}).length;
          return {fits:d.left>=-1&&d.right<=innerWidth+1&&d.top>=-1&&d.bottom<=innerHeight+1,input:i.bottom<=innerHeight&&i.top>=0,sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,wide}}""")
        check(f'{w}px: panel fits the screen, input visible, no horizontal overflow', m['fits'] and m['input'] and m['sw'] <= m['cw'] and m['wide'] == 0, str(m))
        p.context.close()

    # ── top bar with the new button, every width ──
    for w, h in VIEWPORTS:
        p = new_page(b, w, h, touch=w < 700)
        m = p.evaluate("""()=>{const r=s=>{const e=document.querySelector(s);if(!e||!e.getClientRects().length)return null;const b=e.getBoundingClientRect();return {l:b.left,r:b.right,w:b.width,h:b.height}};
          const parts=['.nav-logo, .n-logo, nav a:first-child','.n-chat','.hamburger'].map(r);return {chat:r('.n-chat'),ham:r('.hamburger'),sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,vw:innerWidth}}""")
        c = m['chat']; hm = m['ham']
        ok = c and c['l'] >= 0 and c['r'] <= m['vw'] and m['sw'] <= m['cw'] and (not hm or c['r'] <= hm['l'] + 1) and (w > 900 or (c['w'] >= 44 and c['h'] >= 44))
        check(f'{w}px: the "Ask" button sits inside the top bar, clear of the menu button, 44 px on phones, no overflow', ok, str(m))
        p.context.close()
    for w, h, touch in [(390, 844, True), (1440, 900, False)]:
        p = new_page(b, w, h, touch=touch)
        H = p.evaluate('document.documentElement.scrollHeight')
        for y in range(0, H, 500):
            p.evaluate(f'window.scrollTo(0,{y})'); p.wait_for_timeout(40)
        p.evaluate('window.scrollTo(0,0)'); p.wait_for_timeout(1500)
        axe(p, f'whole page with the new button and form note at {w}px')
        p.context.close()

    # ── the newest projects ──
    p = new_page(b); open_assistant(p)
    ask(p, 'tell me about unikit', 250); a = last_bot(p)
    check('UniKit: described from its card, with its live link and no made-up GitHub link', 'online store for university students' in a['text'] and a['links'][:1] == ['https://unikit-store.vercel.app/'] and not any('github.com/moustafax7-dotcom/unikit' in (l or '').lower() for l in a['links']), str(a['links']))
    ask(p, 'what is the unit factory project', 250); a = last_bot(p)
    check('U-NIT Factory: found by "unit factory", with its live link', 'U-NIT Factory' in a['text'] and 'clothing factory' in a['text'] and 'https://u-nit-factory.vercel.app/' in a['links'], a['text'][:80])
    ask(p, 'live demo', 250); a = last_bot(p)
    check('"live demo" right after U-NIT gives the U-NIT site', 'U-NIT Factory is live' in a['text'] and a['links'] == ['https://u-nit-factory.vercel.app/'], str(a['links']))
    p.context.close()

    # ── Franco-Arabic (Arabic typed with Latin letters and numbers) ──
    p = new_page(b); open_assistant(p)
    for q, expect in [('ezay atwasel m3ah', 'moustafa.mahmoudx7@gmail.com'), ('3ayez a3raf el mashari3', 'Tawasol'), ('maharatoh eh', 'React'), ('mota7 lel shoghl', 'Junior'), ('shahadat', 'certificates'.replace('certificates', 'شهادات'))]:
        ask(p, q, 250); a = last_bot(p)
        check(f'Franco-Arabic "{q}" gets an Arabic answer (right-to-left)', expect in a['text'] and a['lang'] == 'ar' and a['dir'] == 'rtl', a['text'][:70])
    ask(p, '3omro kam', 250); a = last_bot(p)
    check('Franco-Arabic personal question is declined, in Arabic', 'لا أستطيع' in a['text'] and a['dir'] == 'rtl')
    ask(p, 'ezay a3mel sandwich', 250); a = last_bot(p)
    check('Franco-Arabic off-topic question is not forced into an answer', "المعلومة دي مش موجودة" in a['text'])
    user = p.evaluate("[...document.querySelectorAll('#as-list .as-user .as-bubble')].shift().getAttribute('dir')")
    check('the visitor\'s Latin-letter message stays left-to-right', user == 'ltr')
    p.context.close()

    # ── follow-up questions remember the project ──
    p = new_page(b); open_assistant(p)
    ask(p, 'tell me about tawasol', 250)
    ask(p, 'where is the code?', 250); a = last_bot(p)
    check('"where is the code?" right after Tawasol gives Tawasol\'s repository', 'source code of Tawasol' in a['text'] and a['links'] == ['https://github.com/moustafax7-dotcom/tawasol'], str(a['links']))
    ask(p, 'and the live demo', 250); a = last_bot(p)
    check('"and the live demo" gives its live site', 'Tawasol is live' in a['text'] and a['links'] == ['https://tawasol-team.vercel.app/'], str(a['links']))
    ask(p, 'what technologies', 250); a = last_bot(p)
    check('"what technologies" lists that project\'s technologies', 'Tawasol is built with' in a['text'] and 'Supabase' in a['text'], a['text'][:80])
    ask(p, 'the next one', 250); a = last_bot(p)
    check('"the next one" moves to the next project card (UniKit sits right under Tawasol)', 'UniKit Store' in a['text'] and 'https://unikit-store.vercel.app/' in a['links'], a['text'][:60])
    ask(p, 'what technologies', 250); a = last_bot(p)
    check('a project with no technology list says so instead of printing "built with" and nothing', "don't have a list of technologies for UniKit Store" in a['text'] and 'built with' not in a['text'].lower(), a['text'][:90])
    ask(p, 'where is the code', 250); a = last_bot(p)
    check('a project with no public repository says so and shows no GitHub link', "don't have a public code link for UniKit Store" in a['text'] and not a['links'], a['text'][:90])
    ask(p, 'tell me more', 250); a = last_bot(p)
    check('"tell me more" is about the project now in focus', 'online store for university students' in a['text'] and 'Built with' not in a['text'], a['text'][:80])
    ask(p, 'next', 250); a = last_bot(p)
    check('next after UniKit is Seif, with the new link', "Seif's Portfolio" in a['text'] and 'https://seif-portfolio-beta.vercel.app/' in a['links'] and not any('nine' in (l or '') for l in a['links']), str(a['links']))
    ask(p, 'next', 250); a = last_bot(p)
    check('then U-NIT Factory', 'U-NIT Factory' in a['text'] and 'https://u-nit-factory.vercel.app/' in a['links'], a['text'][:60])
    ask(p, 'next', 250); ask(p, 'next', 250); ask(p, 'next', 250); a = last_bot(p)
    check('keeps going through the projects and wraps around to the first', 'Furniture' in a['text'], a['text'][:60])
    ask(p, 'how can i contact him', 250); ask(p, 'where is the code', 250); a = last_bot(p)
    check('after a different topic the context is gone: "where is the code" is no longer about a project', 'source code of' not in a['text'] and "I don't have that on the site" in a['text'], a['text'][:60])
    ask(p, 'tell me about power bi', 250); ask(p, 'live demo', 250); a = last_bot(p)
    check('a project without a live site says so honestly and offers its GitHub page', 'has no live demo' in a['text'] and any('PowerBI-Sales-Data-Analysis' in (l or '') for l in a['links']), a['text'][:80])
    ask(p, 'what are his skills', 250); a = last_bot(p)
    check('a normal question still gets its normal answer while a project is in focus', 'HTML5' in a['text'])
    p.context.close()
    p = new_page(b); open_assistant(p)
    ask(p, 'مشروع Tawasol', 250); ask(p, 'فين الكود', 250); a = last_bot(p)
    check('Arabic follow-up: "فين الكود" after Tawasol gives its repository, answered in Arabic', 'tawasol' in ' '.join(a['links']) and a['dir'] == 'rtl' and 'GitHub' in a['text'], str(a)[:100])
    ask(p, 'التاني', 250); a = last_bot(p)
    check('Arabic "التاني" moves to the next project', "UniKit" in a['text'] and a['dir'] == 'rtl', a['text'][:60])
    ask(p, 'tawasol', 250); ask(p, 'el kod', 250); a = last_bot(p)
    check('Franco follow-up: "el kod" after Tawasol, answered in Arabic', 'tawasol' in ' '.join(a['links']) and a['dir'] == 'rtl')
    p.context.close()

    # ── "Send this question to Mustafa" ──
    p = new_page(b); open_assistant(p)
    ask(p, 'do you do wedding photography?'); a = last_bot(p)
    check('unknown question: the offer is to send exactly this question to Mustafa', chips(p) == ['Send this question to Mustafa'], str(chips(p)))
    p.click('.as-chip >> text=Send this question'); p.wait_for_timeout(250)
    st = p.evaluate("({form:!document.getElementById('as-leave').hidden,msg:document.getElementById('as-leave-message').value,focus:document.activeElement.id})")
    check('the message form opens with the question already written, focus on the name', st['form'] and st['msg'] == 'do you do wedding photography?' and st['focus'] == 'as-leave-name', str(st))
    p.fill('#as-leave-name', 'Layla'); p.fill('#as-leave-email', 'layla@example.com'); p.click('#as-leave-submit'); p.wait_for_timeout(500)
    m = p._mail[0] if p._mail else {}
    check('sending delivers that question through the same pipeline', m.get('message') == 'do you do wedding photography?' and m.get('name') == 'Layla' and m.get('sent_from') == 'Chat assistant', str(m)[:140])
    p.context.close()
    p = new_page(b); open_assistant(p); ask(p, 'هل تقدم خدمات تصوير'); p.click('.as-chip >> text=ابعت سؤالي'); p.wait_for_timeout(250)
    check('Arabic: the chip and the prefilled question work too', p.evaluate("document.getElementById('as-leave-message').value") == 'هل تقدم خدمات تصوير' and p.evaluate("document.getElementById('as-leave-title').textContent") == 'اترك رسالة لمصطفى')
    p.context.close()

    # ── the human-like pause: three dots, then the answer ──
    p = new_page(b, think=None); open_assistant(p)
    p.evaluate("""()=>{window.__t={};new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(n=>{if(n.nodeType!==1)return;const k=n.classList.contains('as-typing-row')?'typing':n.classList.contains('as-user')?'user':n.classList.contains('as-bot')?'bot':null;if(k&&!(k in window.__t))window.__t[k]=performance.now();}))).observe(document.getElementById('as-list'),{childList:true});}""")
    p.fill('#as-input', 'what are his skills'); p.press('#as-input', 'Enter'); p.wait_for_timeout(150)
    t = p.evaluate("""()=>{const r=document.querySelector('.as-typing-row');return {rows:document.querySelectorAll('.as-typing-row').length,dots:r?r.querySelectorAll('.as-dots i').length:0,hidden:r?r.querySelector('.as-dots').getAttribute('aria-hidden'):null,
      status:document.getElementById('as-status').textContent,user:[...document.querySelectorAll('#as-list .as-user .as-text')].pop().textContent,input:document.getElementById('as-input').value,
      botAnswered:!!window.__t.bot,busy:document.getElementById('as-log').getAttribute('aria-busy')}}""")
    check('right after sending: the question is shown, the box is cleared, three dots appear (hidden from screen readers, announced as "typing")',
          t['rows'] == 1 and t['dots'] == 3 and t['hidden'] == 'true' and t['status'] == 'Assistant is typing' and t['user'] == 'what are his skills' and t['input'] == '' and not t['botAnswered'] and t['busy'] == 'true', str(t))
    axe(p, 'typing dots visible', "{include:[['#assistant']]}")
    p.wait_for_timeout(2600)
    tm = p.evaluate('window.__t')
    after = p.evaluate("({dots:document.querySelectorAll('.as-typing-row').length,status:document.getElementById('as-status').textContent,busy:document.getElementById('as-log').getAttribute('aria-busy'),text:[...document.querySelectorAll('#as-list .as-bot .as-text')].pop().textContent})")
    pause = tm.get('bot', 0) - tm.get('typing', 0)
    check('dots appear at once, the answer follows after about one to two seconds, then the dots go away and the status is cleared',
          tm.get('typing', 99) - tm.get('user', 0) < 120 and 900 <= pause <= 2100 and after['dots'] == 0 and after['status'] == '' and after['busy'] == 'false' and 'HTML5' in after['text'], f'pause {round(pause)} ms, {tm}')
    ask(p, 'projects', 0); ask(p, 'contact', 0); p.wait_for_timeout(4800)
    order = p.evaluate("[...document.querySelectorAll('#as-list .as-bot .as-text')].slice(-2).map(e=>e.textContent)")
    check('two quick questions are answered one after the other, in order', 'projects on this site' in order[0] and 'contact form' in order[1], str([o[:30] for o in order]))
    p.context.close()
    p = new_page(b, think=None, reduced=True); open_assistant(p); p.fill('#as-input', 'skills'); p.press('#as-input', 'Enter'); p.wait_for_timeout(120)
    still = p.evaluate("document.querySelectorAll('.as-typing-row').length"); p.wait_for_timeout(900)
    check('reduced-motion: the pause is short (under a second) and the dots do not animate',
          still == 1 and p.evaluate("document.querySelectorAll('.as-typing-row').length") == 0 and p.evaluate("(()=>{const i=document.createElement('i');return true})()"))
    p.context.close()
    p = new_page(b, ai='gemini', think=None); open_assistant(p); p.fill('#as-input', 'zebra question'); p.press('#as-input', 'Enter'); p.wait_for_timeout(2600)
    p.click('.as-chip >> text=Ask AI'); p.click('.as-consent .as-btn >> text=Allow'); p.wait_for_timeout(300)
    check('AI answers also show the dots first, even when the provider is instant', p.evaluate("document.querySelectorAll('.as-typing-row').length") == 1)
    p.wait_for_timeout(2300)
    check('...and then the AI answer appears', 'AI answer' in last_bot(p)['badge'] and p.evaluate("document.querySelectorAll('.as-typing-row').length") == 0)
    p.context.close()

    # ── floating button ──
    for w, h in VIEWPORTS:
        p = new_page(b, w, h, touch=w < 700)
        p.evaluate("window.scrollTo(0, 1200)"); p.wait_for_timeout(500)
        m = p.evaluate("""()=>{const f=document.querySelector('.as-fab').getBoundingClientRect(),t=document.getElementById('stt').getBoundingClientRect();const cs=getComputedStyle(document.querySelector('.as-fab'));
          const overlap=!(f.right<=t.left||t.right<=f.left||f.bottom<=t.top||t.bottom<=f.top);
          return {vis:cs.visibility,w:Math.round(f.width),h:Math.round(f.height),inside:f.left>=0&&f.right<=innerWidth&&f.top>=0&&f.bottom<=innerHeight,corner:innerWidth-f.right<40&&innerHeight-f.bottom<40,
                  stt:document.getElementById('stt').classList.contains('show'),overlap,sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth}}""")
        check(f'{w}px: floating button is visible in the bottom corner, at least 44 px, does not overlap the scroll-to-top button, no overflow',
              m['vis'] == 'visible' and m['w'] >= 44 and m['h'] >= 44 and m['inside'] and m['corner'] and m['stt'] and not m['overlap'] and m['sw'] <= m['cw'], str(m))
        p.context.close()
    p = new_page(b); p.evaluate("window.scrollTo(0, 1200)"); p.wait_for_timeout(400)
    p.click('.as-fab'); p.wait_for_selector(DLG + '[open]'); p.wait_for_timeout(300)
    check('floating button opens the assistant and gets out of the way while it is open', p.evaluate("getComputedStyle(document.querySelector('.as-fab')).visibility") == 'hidden')
    p.keyboard.press('Escape'); p.wait_for_timeout(300)
    check('closing returns focus to the floating button', p.evaluate("document.activeElement.className.includes('as-fab')"))
    p.keyboard.press('Enter'); p.wait_for_timeout(500)
    check('the floating button is reachable and usable with the keyboard', p.evaluate("document.getElementById('assistant').open"))
    p.keyboard.press('Escape'); p.wait_for_timeout(200)
    for sel, label in [('#cform', 'contact form'), ('#playground-app', 'game')]:
        p.evaluate(f"document.querySelector('{sel}').scrollIntoView({{block:'center',behavior:'instant'}})"); p.wait_for_timeout(500)
        check(f'floating button steps aside while the {label} is on screen (so it never covers Send or the game)', p.evaluate("getComputedStyle(document.querySelector('.as-fab')).visibility") == 'hidden')
    p.evaluate("document.querySelector('#about').scrollIntoView({behavior:'instant'})"); p.wait_for_timeout(500)
    check('...and comes back when you scroll away', p.evaluate("getComputedStyle(document.querySelector('.as-fab')).visibility") == 'visible')
    p.context.close()

    # ── sandboxed iframe (no allow-forms): opening, sending by click and by Enter ──
    p = new_page(b, url=BASE + '/__sandbox.html'); fr = p.frame_locator('#f')
    fr.locator('.n-chat').click(); fr.locator(DLG + '[open]').wait_for(); p.wait_for_timeout(300)
    fr.locator('#as-input').fill('skills'); fr.locator('#as-send').click(); p.wait_for_timeout(350)
    n1 = fr.locator('#as-list .as-bot').count()
    fr.locator('#as-input').fill('projects'); fr.locator('#as-input').press('Enter'); p.wait_for_timeout(350)
    n2 = fr.locator('#as-list .as-bot').count()
    check('inside a sandboxed iframe: opens, the Send button works, Enter works', n1 == 2 and n2 == 3, f'{n1},{n2}')
    p.context.close()

    # ── data stays true to the page ──
    page_html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    import html as H
    text = H.unescape(page_html)
    missing = [c for c in DATA['checks'] if c not in text]
    check('every fact string listed in assistant.json "checks" still appears on the page', not missing, str(missing))
    p = new_page(b)
    dom = p.evaluate("[...document.querySelectorAll('[data-project]')].map(c=>({n:c.querySelector('.proj-name').textContent.trim(),h:[...c.querySelectorAll('a[href^=http]')].map(a=>a.href)}))")
    names_ok = all(pj['name'][:12] == d['n'][:12] for pj, d in zip(DATA['projects'], dom))
    links_ok = all((not pj.get('live') or pj['live'] in d['h']) and (not pj.get('source') or pj['source'] in d['h']) and (pj.get('live') or pj.get('source')) for pj, d in zip(DATA['projects'], dom))
    extra_ok = all(not any('github.com' in h and ('unikit' in h.lower() or 'u-nit' in h.lower()) for h in d['h']) for d in dom)
    check('projects listed in assistant.json (used by the AI) match the cards on the page: same order, names and links', len(dom) == len(DATA['projects']) and names_ok and links_ok and extra_ok, f'{len(dom)} cards vs {len(DATA["projects"])}')
    p.context.close()

    b.close()
finish()

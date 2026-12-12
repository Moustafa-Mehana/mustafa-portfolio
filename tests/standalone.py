"""Builds the single-file preview and opens it the way a strict phone viewer would: inside a sandboxed
iframe (allow-scripts only) under a CSP that forbids blob: scripts and everything external.
Run: CHROMIUM_PATH=... python3 tests/standalone.py"""
import re, subprocess, tempfile, threading, http.server, socketserver
from playwright.sync_api import sync_playwright
from _launch import launch_kwargs
from _common import *

out = os.path.join(tempfile.mkdtemp(), 'standalone.html')
subprocess.run(['node', os.path.join(ROOT, 'scripts/build-standalone.mjs'), out], check=True, capture_output=True)
SA = open(out, 'rb').read()
CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src *"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        page = self.path.startswith('/page')
        body = SA if page else b'<!doctype html><iframe id=f src="/page" sandbox="allow-scripts" style="width:100vw;height:100vh;border:0"></iframe>'
        self.send_response(200); self.send_header('Content-Type', 'text/html')
        if page:
            self.send_header('Content-Security-Policy', CSP)
        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)


socketserver.TCPServer.allow_reuse_address = True
sv = socketserver.TCPServer(('127.0.0.1', 0), H); threading.Thread(target=sv.serve_forever, daemon=True).start()
html = SA.decode('utf-8')
check('single file has no blob: URLs, no dynamic import() and no external references', 'createObjectURL' not in html and "import('./" not in html and not re.search(r'(?:src|href)="(?:assets|games|data)/', html))

with sync_playwright() as pw:
    b = pw.chromium.launch(**launch_kwargs())
    c = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True); p = c.new_page(); errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto(f'http://127.0.0.1:{sv.server_address[1]}/'); p.wait_for_timeout(1500); fr = p.frame_locator('#f')
    fr.locator('#playground').scroll_into_view_if_needed(); p.wait_for_timeout(1500)
    check('strict viewer: Sushi Bounce loads (no "could not be loaded")', fr.locator('.sb canvas').count() == 1)
    fr.locator('.n-chat').click(); p.wait_for_timeout(1200)
    check('strict viewer: the assistant opens', fr.locator('#assistant[open]').count() == 1)
    fr.locator('#as-input').fill('what are his skills'); fr.locator('#as-send').click(); p.wait_for_timeout(2400)
    check('strict viewer: the Send button gets an answer', 'React' in ' '.join(fr.locator('#as-list .as-bot .as-text').all_inner_texts()))
    fr.locator('#as-input').fill('ازاي اتواصل معاه'); fr.locator('#as-input').press('Enter'); p.wait_for_timeout(2400)
    check('strict viewer: Enter works and Arabic answers are right-to-left', fr.locator('#as-list .as-bot').last.locator('.as-bubble').get_attribute('dir') == 'rtl')
    fr.locator('#as-close').click(); p.wait_for_timeout(300)
    fr.locator('#certificates').scroll_into_view_if_needed(); fr.locator('.cert-tile').nth(2).click(); p.wait_for_timeout(800)
    check('strict viewer: certificate viewer shows the image', fr.locator('#cert-viewer[open]').count() == 1 and fr.locator('#cv-img').evaluate('e=>e.naturalWidth>0'))
    fr.locator('#cv-close').click(); p.wait_for_timeout(300)
    fr.locator('#cform').scroll_into_view_if_needed(); fr.locator('.f-btn').click(); p.wait_for_timeout(300)
    check('strict viewer: contact form validation works', fr.locator('#f-name[aria-invalid=true]').count() == 1)
    check('no script errors', not errs, str(errs[:2]))
    b.close()
finish()

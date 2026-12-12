"""Shared helpers for tests/contact.py and tests/assistant.py: a static server that applies the
headers from vercel.json (so the real Content-Security-Policy is enforced), a sandboxed-iframe
wrapper page, a check() recorder, and an optional axe-core runner."""
import os, sys, json, threading, http.server, socketserver

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VIEWPORTS = [(320, 640), (360, 740), (390, 844), (768, 1024), (1024, 768), (1440, 900), (1920, 1080)]

_vercel = json.load(open(os.path.join(ROOT, 'vercel.json')))
HEADERS = [h for rule in _vercel['headers'] if rule['source'] == '/(.*)' for h in rule['headers']]
SANDBOX_PAGE = b'<!doctype html><title>sandbox</title><iframe id="f" src="/index.html" sandbox="allow-scripts allow-same-origin" style="width:100vw;height:100vh;border:0"></iframe>'


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        for h in HEADERS:
            self.send_header(h['key'], h['value'])
        super().end_headers()

    def do_GET(self):
        if self.path.startswith('/__sandbox.html'):
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(SANDBOX_PAGE)))
            self.end_headers()
            self.wfile.write(SANDBOX_PAGE)
            return
        super().do_GET()


def start_server():
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_address[1]}'


results = []
skipped = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))


def finish():
    fails = [r for r in results if not r[1]]
    for s in skipped:
        print('SKIPPED ' + s)
    print(f'\n{len(results) - len(fails)}/{len(results)} checks passed' + (f' ({len(skipped)} skipped)' if skipped else ''))
    sys.exit(1 if fails else 0)


def _axe_source():
    for p in (os.environ.get('AXE_PATH'), os.path.join(ROOT, 'node_modules', 'axe-core', 'axe.min.js')):
        if p and os.path.exists(p):
            return open(p, encoding='utf-8').read()
    return None


_AXE = _axe_source()
AXE_RUN = "axe.run(%s,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa','best-practice']}}).then(r=>r.violations.map(v=>v.id+': '+v.nodes.slice(0,2).map(n=>n.target.join(' ')).join(' | ')))"


def axe(page, name, context='document'):
    """Run axe-core on the current state. Needs axe-core (npm i axe-core, then AXE_PATH=...)."""
    if _AXE is None:
        if not any('axe' in s for s in skipped):
            skipped.append('axe-core checks (axe-core not found; run `npm i axe-core` and set AXE_PATH)')
        return
    page.evaluate(_AXE)
    violations = page.evaluate(AXE_RUN % context)
    check(f'axe: {name}', not violations, '; '.join(violations)[:300])


def install_csp_watch(context):
    """Records every CSP violation the page reports (securitypolicyviolation events)."""
    context.add_init_script("window.__csp=[];document.addEventListener('securitypolicyviolation',e=>window.__csp.push(e.violatedDirective+' '+e.blockedURI));")


def csp_violations(page):
    return page.evaluate('window.__csp || []')

// Builds ONE self-contained HTML file (CSS, JS, fonts, images and data inlined) that opens by
// double-click or in a phone's HTML viewer. It uses no blob: URLs, no dynamic import and no network. For previews only: the real site stays multi-file.
// Usage: node scripts/build-standalone.mjs [output.html]
import { readFileSync, writeFileSync, mkdirSync, statSync } from 'node:fs';
import { dirname, extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const out = process.argv[2] || join(root, 'dist', 'mustafa-portfolio-standalone.html');
const read = (p) => readFileSync(join(root, p), 'utf8');
const MIME = { '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.pdf': 'application/pdf', '.woff2': 'font/woff2' };
const uri = (p) => `data:${MIME[extname(p)] || 'application/octet-stream'};base64,${readFileSync(join(root, p)).toString('base64')}`;
const once = (html, from, to) => {
  if (!html.includes(from)) throw new Error(`build-standalone: expected to find ${from.slice(0, 60)}`);
  return html.replace(from, () => to);
};
const cssWithFonts = (p) => read(p).replace(/url\((['"]?)(assets\/fonts\/[^'")]+)\1\)/g, (_, _q, f) => `url(${uri(f)})`);

let html = read('index.html');

// 1. nothing to preload when everything is inline
html = html.replace(/\s*<link rel="preload"[^>]*>/g, '');

// 2. stylesheets (sections.css is loaded lazily on the real site, plus a <noscript> twin: both go away)
html = once(html, '<link rel="stylesheet" href="style.css" />', `<style>\n${cssWithFonts('style.css')}\n</style>`);
html = html.replace(/\s*<link rel="stylesheet" href="assets\/sections.css" media="print"[^>]*>/, '');
html = html.replace(/\s*<noscript><link rel="stylesheet" href="assets\/sections.css" \/><\/noscript>/, '');
html = once(html, '<link rel="stylesheet" href="assets/assistant.css" />', `<style>\n${cssWithFonts('assets/sections.css')}\n${cssWithFonts('assets/assistant.css')}\n</style>`);

// 3. scripts. main.js is inline. The two lazily loaded ES modules (assistant.js, games/sushi-bounce.js)
//    are turned into plain inline scripts that register themselves in window.__inlineModules, and
//    main.js reads them from there instead of calling import(). Nothing is fetched or created at run
//    time, so the file also works in strict viewers (sandboxed iframes, CSP without blob:, phone apps).
const inlineModule = (name, source) => {
  const names = [];
  const body = source.replace(/^export\s+((?:async\s+)?(?:function|const|let|class)\s+)(\w+)/gm, (_, kind, id) => {
    names.push(id);
    return `${kind}${id}`;
  });
  if (/^\s*(?:import\s|export\s)/m.test(body) || /\bimport\.meta\b/.test(body)) throw new Error(`build-standalone: ${name} still has import/export syntax`);
  return `<script>\n(function () {\n'use strict';\n${body}\n(window.__inlineModules = window.__inlineModules || {})['${name}'] = { ${names.join(', ')} };\n})();\n</script>`;
};
let js = read('main.js');
js = once(js, "import('./assistant.js')", "Promise.resolve(window.__inlineModules['assistant'])");
js = once(js, "import('./games/sushi-bounce.js')", "Promise.resolve(window.__inlineModules['sushi'])");
const assistantJson = JSON.stringify(JSON.parse(read('data/assistant.json')));
html = once(
  html,
  '<script src="main.js"></script>',
  [
    `<script type="application/json" id="assistant-data">${assistantJson}</script>`,
    inlineModule('assistant', read('assistant.js')),
    inlineModule('sushi', read('games/sushi-bounce.js')),
    `<script>\n${js}\n</script>`,
  ].join('\n')
);

// 4. local files in attributes (images, CV) become data URIs
let inlined = 0;
html = html.replace(/(\b[\w-]+=)"((?:assets|data)\/[^"#?]+\.(?:jpg|jpeg|png|webp|svg|pdf|woff2))"/g, (_, attr, file) => {
  inlined += 1;
  return `${attr}"${uri(file)}"`;
});

const left = html.match(/\b[\w-]+="(?:assets|games|data)\/[^"]+"/g);
if (left) throw new Error(`build-standalone: local references left: ${left.slice(0, 5).join(', ')}`);

mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, html);
console.log(`Wrote ${out} (${Math.round(statSync(out).size / 1024)} KB, ${inlined} files inlined)`);

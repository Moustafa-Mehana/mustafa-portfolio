# Mustafa Mahmoud — Portfolio

Static site: plain HTML, CSS and JavaScript (no framework, no build step).
Production: https://mustafa-portfolio-lyart.vercel.app/

## Run locally
    python3 -m http.server 8000      # then open http://localhost:8000

## Things you edit most
| What | Where |
|---|---|
| CV | replace `assets/Mustafa_Mahmoud_CV.pdf` (keep the file name) |
| Featured repos in the GitHub section | the `.repo-card[data-repo]` blocks in `index.html` (stars/dates are filled from the API) |
| Contact form endpoint | `action` attribute of `<form id="cform">` in `index.html` (currently `https://formspree.io/f/moustafa` — replace with your real Formspree form ID) |
| Hero / About numbers | derived automatically from `data-project`, `data-status`, `data-training`, `data-credential`, `data-language` attributes |
| GitHub calendar | `api/github-contributions.js` needs `GITHUB_TOKEN` (+ optional `GITHUB_USERNAME`) in Vercel — see `docs/github-setup.md` |
| Hide repos from the live list | `HIDDEN_REPOS` at the top of the GitHub section in `main.js` |
| Certificates | add images to `assets/certificates/`, add an entry to `data/certificates.json`, run `node scripts/build-certificates.mjs` |
| Game tuning | constants at the top of `games/sushi-bounce.js` (all values come from the reference source, see docs/REPORT.md §A) |
| Projects not shown yet | `docs/unverified-projects.html` (move a card into the projects grid once its repo/demo is confirmed) |

## Checks
    pip install playwright && playwright install chromium
    # no bundled browser? point the tests at any Chromium/Chrome:  CHROMIUM_PATH=/path/to/chrome python3 tests/features.py
    # optional: SHOTS_DIR=/tmp/shots (screenshots) and PERF_OUT=/tmp/perf.json keep docs/ untouched
    # optional: npm i axe-core, then AXE_PATH=node_modules/axe-core/axe.min.js adds accessibility checks
    python3 tests/regression.py          # mocks GitHub + FormSubmit, sends nothing real
    python3 tests/features.py            # certificates, projects, Playground (Sushi Bounce only), responsive
    python3 tests/github.py              # GitHub section
    python3 tests/contact.py             # contact form: validation, every failure mode, cooldown, no-JS, sandboxed iframe, CSP
    python3 tests/assistant.py           # chat assistant: English/Arabic, typos, consent flow, leave-a-message, a11y, CSP
    python3 tests/csp.py                 # walks the whole site with the real Content-Security-Policy
    python3 tests/standalone.py          # the one-file preview inside a strict sandboxed viewer
    python3 tests/perf.py                # timings (noisy; thresholds can flap on slow machines)
    node --test tests/api.test.mjs tests/chat.test.mjs tests/assistant-engine.test.mjs
Contact form, chat assistant and the optional AI function are explained in `docs/CONTACT-AND-ASSISTANT.md`.
A single-file preview can be built with `node scripts/build-standalone.mjs`.
On GitHub the same checks run automatically (`.github/workflows/tests.yml`).

## Credits
Fonts: Geist, Geist Mono, Instrument Serif (SIL OFL 1.1, see `assets/fonts/LICENSE-*.txt`).
Icons: subset of Devicon v2.17.0 (MIT).

# Portfolio V5 — change log (for review before committing)

## Content
- **Seif's Portfolio** → Live Demo is now `https://seif-portfolio-beta.vercel.app/` (button, clickable screenshot, browser-bar URL); "GitHub Pages" text/tag replaced by Vercel. Screenshot file unchanged.
- **Projects** (existing section, no new section/filters): Furniture → Tawasol → Seif (all three as the same compact card with screenshot, Source and Live demo; Tawasol demo `tawasol-team.vercel.app`, Seif demo on Vercel; Tawasol screenshot `assets/projects/tawasol.webp`) → **Power BI Sales Dashboard** → **Adidas Global Sales & Financial Performance Dashboard**. The two analytics cards link to their real GitHub repos (no live demo exists). Descriptions/tags come from each repo's README.
- **Certificates** 7 → 10: DEPI *Business English Track — Round 4* (Berlitz, Nov 2025 – Jul 2026, right under the DEPI React certificate), ITI *Web Development using React* (144 hrs, 12 Jul – 22 Aug 2026) and DataCamp *Introduction to SQL* (2 hrs, 30 Oct 2025). Order: DEPI React → DEPI Business English → ITI → NTI → ITIDA Gigs → DataCamp SQL → Huawei → workshops → olympiad. Categories/filters/viewer unchanged. Counters are derived from the DOM/JSON.
- **Games**: Bug Hunter removed (module, tab, CSS, loader code). Sushi Bounce is the only game; the Playground has a single panel and no tabs.

## Fixes found while testing
- Certificate viewer: tapping *Next* on a phone while a **portrait** scan (ITI) was shown closed the viewer (the backdrop-click handler measured the dialog after it had resized). Fixed in `main.js`; the dialog also keeps a steadier height on phones (`assets/sections.css`).
- Project screenshots use each image's own aspect ratio (`--ar`), so nothing is cropped.

## Assets added
`assets/projects/powerbi-sales-dashboard.webp`, `assets/projects/adidas-sales-dashboard.webp`, `assets/projects/tawasol.webp`, `assets/certificates/depi-business-english-berlitz*.jpg` (Excel sheet-tab bar trimmed, dashboard untouched), `assets/certificates/iti-web-development-react{,-thumb}.jpg`, `assets/certificates/datacamp-introduction-to-sql{,-thumb}.jpg`.

## Tests
`tests/_launch.py` lets every test run with `CHROMIUM_PATH=/path/to/chrome`. Bug Hunter checks were replaced by checks that it is gone and that Sushi Bounce / the Playground still work; new checks cover project order, links, screenshots, certificate order and metadata.

## Review locally
    npx serve .            # or: python3 -m http.server 8000   → http://localhost:8000
Then check: Projects at 360/390/768/1024/1440 px, certificate viewer (open ITI on a phone-size window and press Next), Sushi Bounce (keyboard, mouse, touch), and open the Seif demo URL.

- **CSS cleanup**: the oversized "featured project" card styles (`.feat-proj*`, `.proj-facts`, `.proj-points`) were removed because no card uses them any more (38 rules, ~4.5 KB). Verified: 810 DOM elements keep identical geometry and key computed styles at 390/768/1440 px before and after.
- **Tests**: `tests/_launch.py` also exports `IGNORE_SYNTHETIC_MOVE`; Playwright 1.63 fires a fake pointer move at (0,0) on page open, which made the "cursor stays dormant until a real mouse move" checks fail.
- **Contact form** now delivers through FormSubmit to Gmail (needs the one-time activation in `docs/CONTACT-AND-ASSISTANT.md`). Validation, honest failures with a pre-filled mailto, honeypot, 30 s cooldown and 3 per session, works without JavaScript and in sandboxed iframes. The old `formspree.io/f/moustafa` address looked like a placeholder.
- **Chat assistant** (`assistant.js`, `data/assistant.json`, `assets/assistant.css`) in the top bar and the phone menu: English and Arabic, typo tolerant, answers from the site's own data, refuses personal questions, "Leave a message" through the same sender. Optional Gemini/Groq through `api/chat.js` after the visitor agrees.
- **Security**: Content-Security-Policy in `vercel.json`.
- **Tests added**: `contact.py`, `assistant.py`, `csp.py`, `chat.test.mjs`, `assistant-engine.test.mjs`.
- `scripts/build-standalone.mjs` builds the one-file preview.
- **Assistant polish**: floating chat button (hides near the contact form and the game), and a WhatsApp-style typing indicator with a one to two second pause before each answer.
- **Standalone preview** no longer uses blob: or dynamic import, so it works in strict phone viewers (`tests/standalone.py`).
- **Assistant**: understands Franco-Arabic, remembers the project under discussion for follow-ups (code, live demo, technologies, more, next), and offers "Send this question to Mustafa" with the question prefilled.
- **Copy email button** in the contact section, and **GitHub Actions** (`.github/workflows/tests.yml`) that runs the tests on every push. The original CV (`assets/Mustafa_Mahmoud_CV.pdf`) is unchanged.
- **Projects** now: Furniture, Tawasol, UniKit Store (new), Seif, U-NIT Factory (new, with the preview image), then Power BI and Adidas. Furniture and Seif have new live links.
- **Certificate** added: DevFest Cairo 2026 (GDG Cairo, attendance, 19 Dec 2026), placed with the workshops and participation certificates. Total: 11.
- **Certificate** added: Buildathon 2026 (ASaaSI Middle East and UXaweya, 9 Dec 2026, 5 hours). The photo was rotated and cropped. Total: 12.

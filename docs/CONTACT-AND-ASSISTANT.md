# Contact form and chat assistant

This file explains how the contact form delivers to Gmail, how to edit the chat assistant, how to switch on the optional AI, and what is still unverified.

## 1. Contact form

**How it delivers.** The form posts to [FormSubmit](https://formsubmit.co), a free service that needs no account. FormSubmit emails the message to `moustafa.mahmoudx7@gmail.com`.

- With JavaScript: `fetch` posts JSON to `https://formsubmit.co/ajax/moustafa.mahmoudx7@gmail.com` (the `data-ajax` attribute on the form).
- Without JavaScript: the browser does a normal POST to the `action` address and FormSubmit sends the visitor back to `/?sent=1#contact`.
- The chat assistant's "Leave a message" uses the same sender, the same limits and the same address.

**One-time activation (you must do this once).**
1. Open the live site and send a real message from the form.
2. FormSubmit sends an email to your Gmail asking you to confirm the address. Look in Spam and Promotions too.
3. Click the confirm button in that email.
4. Send a second test message. It should arrive in your inbox with a table of name, email, subject and message. The visitor's address is set as Reply-To.

Until step 3 is done, FormSubmit refuses messages. The form then shows an honest "could not be sent" note with an email link that has the visitor's text filled in. I could not test this against the real service from my environment, so the activation behaviour comes from FormSubmit's public description, not from my own test.

**Optional hardening (after activation).** FormSubmit can give you a random alias to use in place of your email address in the URL. If you want that, replace the address in the form's `action` and `data-ajax` attributes in `index.html` and nowhere else. Check FormSubmit's current documentation for the exact steps. The address is already public on the site, so this is optional.

**What the form does.**
- Inline validation with `aria-invalid` and `aria-describedby`, focus on the first error, a busy state, and a success box announced as a status message.
- Failures (HTTP error, "not activated", network, bad answer) keep the visitor's text and offer a pre-filled `mailto:` link and WhatsApp.
- A hidden `_honey` field (bots only), a 30 second pause between messages and at most 3 messages per browser session. These limits are counted in the browser, so they stop accidents and lazy bots, not a determined attacker. FormSubmit has its own server-side limits.
- Send works by click and by Enter without relying on the browser's form submission, so it also works in sandboxed iframes and in-app HTML viewers. The normal `submit` handler stays as a fallback.

**Manual test checklist (after deploying).**
- [ ] Send with empty fields: three errors, focus on the name.
- [ ] Send a real message: success box appears, the email arrives in Gmail.
- [ ] Switch the phone to airplane mode and send: failure note, text kept, email link works.
- [ ] Send twice quickly: the second one is refused with a note.
- [ ] Open the page in the in-app viewer you use on your phone and press Send.
- [ ] Turn JavaScript off in the browser and send: the normal POST works and you land on `/?sent=1#contact`.

## 2. Chat assistant

**Where the pieces are.**

| File | Purpose |
| --- | --- |
| `assistant.js` | The assistant: matching engine and the dialog. Loaded only when someone points at or opens the "Ask" button. |
| `data/assistant.json` | Every answer, suggested question, the personal-question refusal, the AI consent texts and the project list. |
| `assets/assistant.css` | Styles. Uses the site's own colours and fonts. |
| `api/chat.js` | Optional AI function (section 3). |
| `index.html` | The "Ask" button in the top bar, the menu item on phones, and the `<dialog id="assistant">`. |

**How it answers.** It scores your words against the keywords of each answer in `data/assistant.json`, in English and Arabic at once. Arabic letters are normalised (أ إ آ، ى ي، ة ه and so on), and one typo or a swapped pair of letters is tolerated. If nothing scores high enough it says it does not know and offers to leave a message. It never guesses.

**Franco-Arabic.** Arabic typed with Latin letters and numbers ("ezay atwasel m3ah", "3ayez a3raf el mashari3") is understood and answered in Arabic. Because vowels are spelled any way people like, it compares consonants only ("mashari3", "masharee3" and "mashro3" all reduce to "mshr3"). Add more spellings to the `fr` list of an intent in `data/assistant.json`.

**It remembers the project you just asked about.** After "tell me about Tawasol", short questions such as "where is the code?", "and the live demo?", "what technologies?", "tell me more" or "the next one" are about Tawasol (and in Arabic or Franco: "فين الكود", "التاني", "el kod"). Asking about something else clears it. A project without a live site says so and points to its GitHub page. The words for these follow-ups live under `followups` in `data/assistant.json`.

**When it cannot answer**, the button offers "Send this question to Mustafa", which opens the message form with the question already written.

**Projects and certificates are read from the page itself**, so adding a project card or a certificate in `data/certificates.json` updates the assistant's answers with no extra work.

**Editing answers.** Open `data/assistant.json`.
- `intents`: each has `keywords` (en and ar), an `answer` (en and ar) and optional `links`. Add words people might type. Keep every answer true to the site. Plain, personal wording, no long dashes.
- `chips`: the suggested questions.
- `decline`: the personal questions it refuses (age, salary, family and so on).
- `projects`: used only by the AI so it can describe the projects. Keep it in step with the cards on the page (a test compares them).
- `checks`: facts the answers rely on. `tests/assistant.py` fails if one of these strings disappears from `index.html`, so an answer cannot silently become wrong when you edit the page.

**Floating button and typing dots.** Besides the "Ask" button in the top bar, a round chat button floats in the bottom corner (above it sits the scroll-to-top button). It hides itself while the chat is open and while the contact form or the Sushi Bounce game is on screen, so it never covers Send or the game controls. After a question the assistant shows three animated dots for about one to two seconds (a bit longer for longer answers, 0.5 s with reduced motion), then the full answer appears. Several quick questions are answered one after another, in order. To change the pause, edit `thinkMs()` in `assistant.js`. Tests skip the pause with `window.__assistantThinkMs = 0`; leave that variable alone on the real site.

**Behaviour.** It says it is an automated assistant and not you. It refuses personal questions. Every message from a visitor or from the AI is added with `textContent`, never `innerHTML`, and links are limited to an allow-list.

## 3. Optional AI (Gemini or Groq)

The assistant works without this. The AI is used only when a question is not covered, and only after the visitor presses "Allow for this chat". The consent text names the real provider. If the function is missing, has no key or fails, the assistant falls back to its built-in answers.

**Set up on Vercel.**
1. Get a key. Gemini: Google AI Studio. Groq: console.groq.com. Both have a free tier.
2. Vercel dashboard, your project, Settings, Environment Variables. Add:

| Name | Value |
| --- | --- |
| `AI_PROVIDER` | `gemini` or `groq` |
| `GEMINI_API_KEY` | your Gemini key (if using Gemini) |
| `GROQ_API_KEY` | your Groq key (if using Groq) |
| `GEMINI_MODEL` / `GROQ_MODEL` | optional model name (see the note below) |
| `ALLOWED_ORIGINS` | optional, comma separated. Default is `https://mustafa-portfolio-lyart.vercel.app` |

3. Redeploy (Deployments, the three dots, Redeploy). Environment variables only apply to new deployments.
4. Open `https://mustafa-portfolio-lyart.vercel.app/api/chat` in the browser. You should see `{"ai":true,"provider":"gemini"}` (or groq). `{"ai":false,...}` means the key or provider name is missing.
5. Open the assistant, ask something it does not know, press "Ask AI", then "Allow for this chat".

**Never put a key in the repository, in `index.html` or in a test.** Keys live only in Vercel.

**What the function does.** Only the site's origin may call it. It accepts at most 6 messages of 500 characters, and 4 KB per request. It limits each visitor to 6 requests a minute and 30 a day, and the whole site to 400 a day. That counting is in the memory of one server instance, so treat it as a brake, not a guarantee. The provider's own free quota is the hard limit. The visitor's text is never written to the logs (only the provider's status code is). The model is told to answer only from the facts in `data/assistant.json` and `data/certificates.json`, to decline personal questions, and to answer in the visitor's language.

**What I could and could not verify.**
- Provider privacy, as I read it: Google's Gemini API terms say that on the free tier, content may be used to improve Google's products and may be read by human reviewers, and that the paid-service terms apply in the EEA, Switzerland and the UK. The copy of the terms I could open was an older version, so re-read the current terms before relying on this. Groq's documentation says it does not retain inference data by default, but that logs may be kept for reliability and abuse checks. The consent texts in `data/assistant.json` say these things in plain words. Edit them if the providers' terms change.
- Free-tier quotas change often. I did not copy any numbers. Check the limits in your Google AI Studio and Groq dashboards.
- The default model names in `api/chat.js` (`gemini-2.5-flash`, `llama-3.3-70b-versatile`) are my best guess and I could not confirm that they exist today. If the AI never answers, open the provider's model list and set `GEMINI_MODEL` or `GROQ_MODEL` to a current one.
- I could not reach Gemini, Groq or FormSubmit from my environment. All provider behaviour in the tests is mocked. Real answers and real email delivery are unverified until you try them.

## 4. Security headers

`vercel.json` now sends a Content-Security-Policy. It allows scripts only from the site itself plus two hashed inline pieces in `index.html`: the one-line script that adds the `js` class, and the `onload` handler that loads `assets/sections.css`. Connections are allowed to the site, `api.github.com` and `formsubmit.co`. Forms may post to the site and `formsubmit.co`.

If you edit either of those two inline pieces, the hash must change or the browser will block them. `tests/contact.py` checks that the hashes still match. To recompute one:

```
printf %s "document.documentElement.classList.add('js');" | openssl dgst -sha256 -binary | base64
```

Put the result in `vercel.json` as `'sha256-...'`. To remove the need for hashes you could replace the `onload` trick with a normal `<link rel="stylesheet">`.

## 5. Preview as a single HTML file

```
node scripts/build-standalone.mjs            # writes dist/mustafa-portfolio-standalone.html
```

The file has the CSS, JavaScript, fonts, images, CV and assistant data inside it. It uses no `blob:` URLs and no dynamic `import()`, so it also works in strict phone viewers (sandboxed iframes). `tests/standalone.py` opens it that way. It is for previews on a phone or by double-click. GitHub contributions and the AI need the real site, and the contact form needs the internet.

## 6. Tests

```
node --test tests/chat.test.mjs tests/assistant-engine.test.mjs tests/api.test.mjs
CHROMIUM_PATH=/path/to/chrome AXE_PATH=node_modules/axe-core/axe.min.js python3 tests/contact.py
CHROMIUM_PATH=/path/to/chrome AXE_PATH=node_modules/axe-core/axe.min.js python3 tests/assistant.py
CHROMIUM_PATH=/path/to/chrome python3 tests/csp.py
CHROMIUM_PATH=/path/to/chrome python3 tests/standalone.py
```

`npm i axe-core` provides the accessibility engine. Without it those checks are skipped and the run says so.

## 7. Other additions

**Copy email button.** In the contact section, under the links. It copies the address, announces "Copied to the clipboard." and falls back to showing the address in plain text if the browser blocks copying (for example in some phone viewers).

**Automatic tests on GitHub (`.github/workflows/tests.yml`).** On every push to `main` and every pull request, GitHub runs the syntax and data checks, the Node unit tests and the browser suites (regression, features, github, contact, assistant, csp, standalone) in a clean Ubuntu machine. It never deploys and uses no secrets. The timing test (`perf.py`) runs too but only reports, because timings vary on shared machines. I validated the workflow file and ran its steps locally, but I could not run it on GitHub itself. If a run fails on the first try, open the Actions tab, open the failing step and send me the log. Action versions (`checkout@v4`, `setup-node@v4`, `setup-python@v5`) are the ones I know; GitHub may suggest newer ones.

**Visit statistics (not added yet).** Vercel Web Analytics is free on the Hobby plan for 50,000 events a month with one month of history (Vercel docs, checked December 2026). Custom events, such as "someone opened the CV" or "someone used the chat", are not available on Hobby, only page views are. To turn it on: Vercel dashboard, your project, Analytics tab, Enable. After that, tell me and I will add the one script line (the CSP already allows scripts from the site itself). Until it is enabled that line would only produce a 404 in the console, so I have not added it.

**Book a call button (not added yet).** It needs a booking link from you (Google Calendar appointment schedule, Cal.com or similar). Send me the link and I will add the button to the contact section.

## 8. Open items that need you

- Confirm `moustafa.mahmoudx7@gmail.com` is the address that should receive messages, then do the one-time activation in section 1.
- The Experience section says "Front-End React Trainee, ITI, Jul 2026 to Present", but the ITI certificate says the course ran 12 July to 22 August 2026. The assistant repeats what the page says. Tell me which is right and I will fix both.
- Choose the AI provider and set the Vercel variables (section 3). Until then the assistant uses its built-in answers only.
- Tell me anything else the assistant should say about you (for example what you are looking for). It only knows what is on the site.

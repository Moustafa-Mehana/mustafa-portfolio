/**
 * Portfolio assistant.
 *
 * 1. Answers in the browser from data/assistant.json plus the projects and certificates that are
 *    already on the page (so the answers never go stale). English and Arabic, with typo tolerance.
 * 2. Optional: for questions it cannot answer it can ask /api/chat (Gemini or Groq), but only after
 *    the visitor agrees. If the function is missing, has no key, or fails, nothing breaks.
 * 3. "Leave a message" goes through the same sender as the contact form (window.PortfolioContact).
 *
 * The matching engine (norm, scoreIntents, buildAnswer) is exported so Node tests can use it.
 * Nothing here touches the DOM until open() is called. User and AI text is only ever put into the
 * page with textContent, never innerHTML.
 */

/* ───────────────────────────── text helpers ───────────────────────────── */

const AR_MARKS = /[\u064B-\u065F\u0670\u0640]/g; // harakat + tatweel
const ARABIC_INDIC = '٠١٢٣٤٥٦٧٨٩';

export function norm(input) {
  return String(input ?? '')
    .toLowerCase()
    .normalize('NFKC')
    .replace(/[٠-٩]/g, (d) => String(ARABIC_INDIC.indexOf(d)))
    .replace(AR_MARKS, '')
    .replace(/[أإآٱ]/g, 'ا')
    .replace(/ى/g, 'ي')
    .replace(/ة/g, 'ه')
    .replace(/ؤ/g, 'و')
    .replace(/ئ/g, 'ي')
    .replace(/[^\p{L}\p{N}+#\s]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Arabic typed with Latin letters usually has a number inside a word: 3ayez, mashari3, sh7adat. */
export function looksFranco(text) {
  return /[a-z][2356789]|[2356789][a-z]/i.test(String(text));
}

export function isArabic(text) {
  const ar = (String(text).match(/[\u0600-\u06FF]/g) || []).length;
  const en = (String(text).match(/[A-Za-z]/g) || []).length;
  return ar > en;
}

const STOP = new Set([
  'the', 'a', 'an', 'is', 'are', 'of', 'to', 'and', 'or', 'it', 'me', 'my', 'you', 'your', 'his', 'him', 'he',
  'does', 'do', 'can', 'could', 'please', 'any', 'have', 'has', 'with', 'for', 'on', 'in', 'at', 'be',
  'هل', 'ما', 'ماذا', 'لو', 'ده', 'دي', 'دا', 'هو', 'هي', 'في', 'من', 'على', 'ان', 'او',
]);

function arabicVariants(token) {
  const out = [token];
  const stripped = token.replace(/^(?:و|ف|ب|ل|ك)?ال/, '');
  if (stripped !== token && stripped.length >= 2) out.push(stripped);
  // Egyptian verb/preposition prefixes (اتواصل, بتعمل, وبيشتغل ...): also try the word without its first letter.
  if (token.length > 4 && /^[\u0600-\u06FF]+$/.test(token)) out.push(token.slice(1));
  return out;
}

/** Edit distance (insert, delete, substitute, swap two neighbours), bailing out early above `max`. */
export function distance(a, b, max = 2) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev2 = null;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let v = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      if (prev2 && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, prev2[j - 2] + 1);
      cur[j] = v;
      if (v < rowMin) rowMin = v;
    }
    if (rowMin > max) return max + 1;
    prev2 = prev;
    prev = cur;
  }
  return prev[b.length];
}

/** Score one keyword against the query: phrase 4, exact 3, same stem or one typo 2, otherwise 0. */
function keywordScore(keyword, query, tokens) {
  if (keyword.includes(' ')) return ` ${query} `.includes(` ${keyword} `) ? 4 : 0;
  let best = 0;
  for (const token of tokens) {
    for (const t of arabicVariants(token)) {
      if (t === keyword) return 3;
      const [short, long] = t.length <= keyword.length ? [t, keyword] : [keyword, t];
      if (short.length >= 4 && long.startsWith(short) && long.length - short.length <= 3) best = Math.max(best, 2);
      else if (keyword.length >= 5 && t.length >= 4 && (keyword.length >= 9 || t[0] === keyword[0])) {
        const max = keyword.length >= 9 ? 2 : 1;
        if (distance(t, keyword, max) <= max) best = Math.max(best, 2);
      }
    }
  }
  return best;
}

/** Consonant skeleton of a Latin word: "mashari3", "masharee3" and "mashro3" all reduce to "mshr3". */
export function skeleton(word) {
  return word.replace(/[aeiouy]/g, '').replace(/(.)\1+/g, '$1');
}

function prepare(query) {
  const q = norm(query);
  const tokens = q.split(' ').filter((t) => t && !STOP.has(t));
  return { q, tokens, skels: tokens.map(skeleton), skel: q.split(' ').map(skeleton).join(' ') };
}

/** Franco-Arabic ("ezay atwasel m3ah"): vowels are spelled any way people like, so compare consonants. */
function francoWordScore(keyword, token, tokenSkeleton) {
  if (token === keyword) return 3;
  const ks = skeleton(keyword);
  if (ks.length >= 4 && tokenSkeleton === ks) return 3;
  if (ks.length >= 5 && distance(tokenSkeleton, ks, 1) <= 1) return 2;
  return 0;
}

/**
 * Phrases score 4 each. Each word in the question counts once, for its best-matching keyword, so the
 * many spellings listed for one word (twasel, atwasel, etwasel) never add up.
 */
function scoreFranco(list, prepared) {
  if (!list || !list.length) return 0;
  let sum = 0;
  const best = prepared.tokens.map(() => 0);
  for (const keyword of list) {
    if (keyword.includes(' ')) {
      const ks = keyword.split(' ').map(skeleton).join(' ');
      if (` ${prepared.skel} `.includes(` ${ks} `)) sum += 4;
      continue;
    }
    prepared.tokens.forEach((token, i) => {
      best[i] = Math.max(best[i], francoWordScore(keyword, token, prepared.skels[i]));
    });
  }
  return sum + best.reduce((a, b) => a + b, 0);
}

function scoreKeywords(list, prepared) {
  let sum = 0;
  for (const keyword of list) sum += keywordScore(keyword, prepared.q, prepared.tokens);
  return sum;
}

/** One exact keyword scores 3, a phrase 4, a typo or word stem 2. Two is enough to answer. */
export const MIN_SCORE = 2;

const META = new Set(['greeting', 'thanks', 'bye', 'help']);

export function compile(data) {
  const words = (k) => [...(k.en || []), ...(k.ar || [])].map(norm).filter(Boolean);
  const franco = (k) => (k.fr || []).map(norm).filter(Boolean);
  const intents = data.intents.map((intent) => ({ ...intent, list: words(intent.keywords), fr: franco(intent.keywords) }));
  const decline = { ...data.decline, list: words(data.decline.keywords), fr: franco(data.decline.keywords) };
  const followups = { kinds: [] };
  for (const [kind, spec] of Object.entries(data.followups || {})) {
    if (!spec || !spec.keywords) continue;
    followups.kinds.push(kind);
    followups[kind] = { ...spec, list: words(spec.keywords), fr: franco(spec.keywords) };
  }
  return { ...data, intents, decline, followups };
}

/** Returns { kind: 'intent' | 'decline' | 'unknown', intent?, score, ranked }. */
/** `page` is optional; with it, a project name in the question ("tell me about Tawasol") wins. */
export function scoreIntents(compiled, query, page) {
  const prepared = prepare(query);
  if (!prepared.q) return { kind: 'unknown', score: 0, ranked: [] };

  const ranked = compiled.intents
    .map((intent) => {
      const plain = scoreKeywords(intent.list, prepared);
      const franco = scoreFranco(intent.fr, prepared);
      let raw = plain + franco;
      if (intent.id === 'projects' && page && matchProject(page.projects, query)) raw += 6;
      return { intent, score: raw > 0 ? raw + (intent.weight - 1) * 0.5 : 0, franco: franco > plain };
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score);

  // "hi, what are his skills" should answer the skills question, not the greeting.
  let best = ranked[0];
  if (best && META.has(best.intent.id)) {
    const other = ranked.find((r) => !META.has(r.intent.id) && r.score >= MIN_SCORE);
    if (other) best = other;
  }

  const declinePlain = scoreKeywords(compiled.decline.list, prepared);
  const declineFranco = scoreFranco(compiled.decline.fr, prepared);
  const declineScore = declinePlain + declineFranco;
  if (declineScore >= 3 && declineScore >= (best ? best.score : 0)) {
    return { kind: 'decline', score: declineScore, ranked, franco: declineFranco > declinePlain };
  }
  if (!best || best.score < MIN_SCORE) return { kind: 'unknown', score: best ? best.score : 0, ranked, franco: false };
  return { kind: 'intent', intent: best.intent, score: best.score, ranked, franco: best.franco };
}

/** A short question that only makes sense right after a project was discussed ("and the code?"). */
export function detectFollowUp(compiled, query, bestScore = 0) {
  const prepared = prepare(query);
  if (!prepared.tokens.length || prepared.tokens.length > 4) return null;
  let kind = null;
  let top = 0;
  let franco = false;
  for (const k of compiled.followups.kinds) {
    const spec = compiled.followups[k];
    const plain = scoreKeywords(spec.list, prepared);
    const fr = scoreFranco(spec.fr, prepared);
    if (plain + fr > top) {
      top = plain + fr;
      kind = k;
      franco = fr > plain;
    }
  }
  return top >= MIN_SCORE && top >= bestScore ? { kind, franco } : null;
}

/* ───────────────────── entities read from the page ───────────────────── */

const GENERIC = new Set([
  'data', 'portfolio', 'sales', 'dashboard', 'global', 'financial', 'performance', 'web', 'development', 'using',
  'track', 'overview', 'introduction', 'summer', 'training', 'program', 'round', 'frontend', 'and', 'for', 'the', 'workshop',
  'store', 'devfest', 'cairo',
]);

export function readProjects(root = document) {
  return [...root.querySelectorAll('[data-project]')].map((card) => {
    const text = (sel) => (card.querySelector(sel)?.textContent || '').replace(/\s+/g, ' ').trim();
    const links = [...card.querySelectorAll('a[href^="http"]')];
    const pick = (re) => links.find((a) => re.test(a.textContent))?.href;
    const name = text('.proj-name');
    const keys = new Set(norm(name).split(' ').filter((t) => t.length >= 3 && !GENERIC.has(t)));
    if (/power bi/i.test(name)) keys.add('power bi');
    if (/u-?nit/i.test(name)) keys.add('unit'); // "U-NIT" is typed as unit, u-nit or u nit
    return {
      name,
      summary: text('.proj-desc'),
      tags: [...card.querySelectorAll('.proj-tag')].map((t) => t.textContent.trim()),
      live: pick(/live/i),
      source: pick(/source|github/i),
      live_status: card.dataset.status === 'live',
      keys: [...keys],
    };
  });
}

export function readCertificates(root = document) {
  return [...root.querySelectorAll('.cert-item')].map((item) => {
    const title = (item.querySelector('.cert-title')?.textContent || '').trim();
    const issuer = (item.querySelector('.cert-issuer')?.textContent || '').trim();
    const date = (item.querySelector('.cert-date')?.textContent || '').trim();
    const keys = new Set(norm(`${title} ${issuer}`).split(' ').filter((t) => t.length >= 3 && !GENERIC.has(t)));
    return { title, issuer, date, keys: [...keys] };
  });
}

function matchProject(projects, query) {
  const prepared = prepare(query);
  return projects.find((p) => p.keys.some((k) => (k.includes(' ') ? ` ${prepared.q} `.includes(` ${k} `) : prepared.tokens.includes(k)))) || null;
}

/* ───────────────────────────── answers ───────────────────────────── */

const JOIN = { en: ', ', ar: '، ' };
const t2 = (obj, lang) => (obj && (obj[lang] || obj.en)) || '';

/** Builds { text, links, followUps } for a scored intent. `page` = { projects, certificates }. */
export function buildAnswer(compiled, result, query, lang, page) {
  const links = (list) => (list || []).map((l) => ({ label: t2(l.label, lang), href: l.href }));

  if (result.kind === 'decline') {
    return { text: t2(compiled.decline.answer, lang), links: links(compiled.decline.links), followUps: [] };
  }
  if (result.kind === 'unknown') {
    return { text: t2(compiled.unknown, lang), links: [], followUps: [], unknown: true };
  }

  const intent = result.intent;
  let text = t2(intent.answer, lang);
  let followUps = [];
  let extraLinks = [];
  let project = null;

  if (intent.id === 'projects') {
    const hit = matchProject(page.projects, query);
    if (hit) {
      const described = describeProject(hit, lang);
      text = described.text;
      extraLinks = described.links;
      project = hit;
    } else {
      const names = page.projects.map((p) => p.name);
      const live = page.projects.filter((p) => p.live_status).length;
      text = lang === 'ar'
        ? `في الموقع ${names.length} مشاريع: ${names.join(JOIN.ar)}. منها ${live} عليها نسخة حية. اسألني عن أي مشروع بالاسم.`
        : `There are ${names.length} projects on this site: ${names.join(JOIN.en)}. ${live} of them have a live demo. Ask me about any of them by name.`;
      followUps = page.projects.slice(0, 5).map((p) => (lang === 'ar' ? `احكي لي عن ${p.name}` : `Tell me about ${p.name}`));
    }
  } else if (intent.id === 'certificates') {
    const prepared = prepare(query);
    const subset = page.certificates.filter((c) => c.keys.some((k) => prepared.tokens.includes(k)));
    const list = subset.length ? subset : page.certificates;
    const lines = list.map((c) => `${c.title} (${c.issuer})`);
    text = lang === 'ar'
      ? `${subset.length ? 'الشهادات المطابقة' : `عند مصطفى ${list.length} شهادات`}: ${lines.join(JOIN.ar)}. تقدر تفتح أي شهادة بالحجم الكامل من قسم الشهادات.`
      : `${subset.length ? 'Matching certificates' : `Mustafa has ${list.length} certificates`}: ${lines.join(JOIN.en)}. You can open any of them full size in the Certificates section.`;
  }

  return { text, links: [...extraLinks, ...links(intent.links)], followUps, project };
}

/** One project in a few lines, with its real links. */
export function describeProject(hit, lang) {
  const tags = hit.tags.length ? hit.tags.join(', ') : '';
  const text = lang === 'ar'
    ? `${hit.name}: ${hit.summary}${tags ? ` التقنيات: ${tags}.` : ''}${hit.live_status ? ' عليه نسخة تعمل أونلاين.' : ''}`
    : `${hit.name}: ${hit.summary}${tags ? ` Built with ${tags}.` : ''}${hit.live_status ? ' It has a live demo.' : ''}`;
  const links = [];
  if (hit.live) links.push({ label: lang === 'ar' ? 'النسخة الحية' : 'Live demo', href: hit.live });
  if (hit.source) links.push({ label: lang === 'ar' ? 'الكود على GitHub' : 'Source on GitHub', href: hit.source });
  return { text, links };
}

/** Answer for a follow-up about `project`. Returns { text, links, followUps, project }. */
export function buildFollowUp(compiled, kind, project, lang, page) {
  const spec = compiled.followups[kind];
  const fill = (template) => String(template || '')
    .replaceAll('{name}', project.name)
    .replaceAll('{tags}', project.tags.join(', '))
    .replaceAll('{summary}', project.summary);
  const linkLabel = { live: lang === 'ar' ? 'النسخة الحية' : 'Live demo', source: lang === 'ar' ? 'الكود على GitHub' : 'Source on GitHub' };
  if (kind === 'next') {
    const i = page.projects.findIndex((p) => p.name === project.name);
    const next = page.projects[(i + 1) % page.projects.length];
    return { ...describeProject(next, lang), followUps: [], project: next };
  }
  if (kind === 'code') {
    return project.source
      ? { text: fill(t2(spec.answer, lang)), links: [{ label: linkLabel.source, href: project.source }], followUps: [], project }
      : { text: fill(t2(spec.none, lang)), links: [], followUps: [], project };
  }
  if (kind === 'live') {
    return project.live
      ? { text: fill(t2(spec.answer, lang)), links: [{ label: linkLabel.live, href: project.live }], followUps: [], project }
      : { text: fill(t2(spec.none, lang)), links: project.source ? [{ label: linkLabel.source, href: project.source }] : [], followUps: [], project };
  }
  const links = kind === 'more' ? describeProject(project, lang).links : [];
  if (!project.tags.length) {
    // The card lists no technologies: say so, and never print "built with ".
    if (kind === 'tech') return { text: fill(t2(spec.none, lang)), links: [], followUps: [], project };
    if (kind === 'more') return { text: project.summary, links, followUps: [], project };
  }
  return { text: fill(t2(spec.answer, lang)), links, followUps: [], project };
}

/** True for hrefs the assistant may render as links. */
export function safeHref(href) {
  if (typeof href !== 'string') return false;
  if (/^#[\w-]+$/.test(href)) return true;
  if (/^assets\/[\w.-]+\.pdf$/.test(href)) return true;
  if (/^mailto:[\w.+-]+@[\w.-]+$/.test(href)) return true;
  try {
    return new URL(href).protocol === 'https:';
  } catch {
    return false;
  }
}

/* ───────────────────────────── the dialog ───────────────────────────── */

const state = {
  ready: false,
  data: null,
  compiled: null,
  page: { projects: [], certificates: [] },
  ai: null, // null = not probed yet, false = unavailable, { provider } = available
  consent: false,
  aiCalls: 0,
  pendingQuestion: '',
  history: [], // plain {role, content} turns, used only if the visitor allows AI
  lang: 'en',
  userMessages: 0,
  usedChips: new Set(),
  context: { project: null },
  queue: Promise.resolve(),
  typingEl: null,
  opener: null,
  els: {},
};

const AI_SESSION_LIMIT = 8;
const MESSAGE_SESSION_LIMIT = 40;

function loadData() {
  const inline = document.getElementById('assistant-data');
  if (inline) return Promise.resolve(JSON.parse(inline.textContent));
  return fetch('data/assistant.json', { headers: { Accept: 'application/json' } }).then((r) => {
    if (!r.ok) throw new Error(`assistant.json ${r.status}`);
    return r.json();
  });
}

const ui = (key) => state.data.ui[state.lang]?.[key] ?? state.data.ui.en[key];

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v == null) continue;
    if (k === 'class') node.className = v;
    else node.setAttribute(k, v === true ? '' : v);
  }
  node.append(...children);
  return node;
}

function setDirection(node, lang) {
  node.setAttribute('lang', lang);
  node.setAttribute('dir', lang === 'ar' ? 'rtl' : 'ltr');
}

function scrollLog() {
  const log = state.els.log;
  log.scrollTop = log.scrollHeight;
}


function clearChips() {
  state.els.list.querySelectorAll('.as-chips').forEach((c) => c.remove());
}

function addMessage(role, text, { links = [], chips = [], badge = '', lang = '' } = {}) {
  if (role === 'bot') hideTyping();
  clearChips();
  const bubble = el('div', { class: 'as-bubble' });
  const p = el('p', { class: 'as-text' }, text);
  bubble.append(p);
  // Bot answers follow the language of the question (an Arabic answer may quote English project
  // names, so counting letters would get it wrong). The visitor's own text is detected.
  setDirection(bubble, lang || (role === 'user' ? (isArabic(text) ? 'ar' : 'en') : state.lang));

  const safeLinks = links.filter((l) => safeHref(l.href) && l.label);
  if (safeLinks.length) {
    const row = el('div', { class: 'as-links' });
    for (const l of safeLinks) {
      const a = el('a', { class: 'as-link', href: l.href }, l.label);
      if (/^https?:/.test(l.href)) {
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.append(el('span', { class: 'sr-only' }, ' (opens in a new tab)'));
      } else if (l.href.startsWith('#')) {
        a.addEventListener('click', (e) => {
          e.preventDefault();
          closeDialog();
          const target = document.querySelector(l.href);
          if (target) target.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
        });
      }
      row.append(a);
    }
    bubble.append(row);
  }
  if (badge) bubble.append(el('p', { class: 'as-badge' }, badge));

  const item = el('li', { class: `as-msg ${role === 'user' ? 'as-user' : 'as-bot'}` });
  const who = el('span', { class: 'sr-only' }, `${role === 'user' ? ui('you') : ui('bot')}: `);
  item.append(who, bubble);
  state.els.list.append(item);

  if (chips.length) addChips(chips);
  scrollLog();
  return item;
}

/** Up to `count` of the suggested questions the visitor has not used yet, in their language. */
function nextChips(lang, count = 3) {
  const list = state.data.chips[lang] || state.data.chips.en;
  return list.filter((c) => !state.usedChips.has(norm(c))).slice(0, count);
}

function addChips(chips) {
  const row = el('li', { class: 'as-chips', 'aria-label': 'Suggestions' });
  const wrap = el('div', { class: 'as-chip-row' });
  for (const chip of chips) {
    const label = typeof chip === 'string' ? chip : chip.label;
    const b = el('button', { type: 'button', class: 'as-chip' }, label);
    b.addEventListener('click', () => (typeof chip === 'string' ? ask(chip) : chip.run()));
    wrap.append(b);
  }
  row.append(wrap);
  state.els.list.append(row);
}

/* ── "typing" dots: like a chat app, the assistant pauses a moment before it answers ── */

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** How long the dots show. About one to two seconds, a little longer for longer answers. */
function thinkMs(text = '') {
  const override = typeof window !== 'undefined' ? window.__assistantThinkMs : undefined; // test hook
  if (typeof override === 'number') return override;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return 500;
  const base = 900 + Math.min(String(text).length, 160) * 6;
  return Math.max(1000, Math.min(2000, base + Math.round((Math.random() - 0.5) * 300)));
}

function showTyping() {
  if (state.typingEl) return;
  const dots = el('span', { class: 'as-dots', 'aria-hidden': 'true' }, el('i'), el('i'), el('i'));
  const row = el('li', { class: 'as-msg as-bot as-typing-row' }, el('div', { class: 'as-bubble as-typing-bubble' }, dots));
  state.els.list.append(row);
  state.typingEl = row;
  state.els.status.textContent = ui('typing');
  state.els.log.setAttribute('aria-busy', 'true');
  scrollLog();
}

function hideTyping() {
  if (!state.typingEl) return;
  state.typingEl.remove();
  state.typingEl = null;
  state.els.status.textContent = '';
  state.els.log.setAttribute('aria-busy', 'false');
}

/* ── AI ── */

async function probeAI() {
  if (state.ai !== null) return state.ai;
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4000);
    const r = await fetch('/api/chat', { headers: { Accept: 'application/json' }, signal: controller.signal });
    clearTimeout(timer);
    const body = r.ok ? await r.json() : null;
    state.ai = body && body.ai === true && (body.provider === 'gemini' || body.provider === 'groq') ? { provider: body.provider } : false;
  } catch {
    state.ai = false;
  }
  return state.ai;
}

function consentText() {
  const provider = state.ai && state.ai.provider;
  return t2(state.data.ai.consent[provider], state.lang);
}

/** "Send this question to Mustafa": opens the message form with the question already written. */
function sendChip() {
  return { label: ui('sendQuestion'), run: () => showLeave({ prefill: state.pendingQuestion }) };
}

function offerAI(question) {
  state.pendingQuestion = question;
  const chips = [{ label: t2(state.data.ai.ask, state.lang), run: askAIFlow }, sendChip()];
  addMessage('bot', t2(state.data.unknown, state.lang), { chips });
}

function askAIFlow() {
  if (state.consent) return callAI(state.pendingQuestion);
  clearChips();
  const item = addMessage('bot', consentText());
  const row = el('div', { class: 'as-consent' });
  const yes = el('button', { type: 'button', class: 'as-btn as-btn-primary' }, t2(state.data.ai.allow, state.lang));
  const no = el('button', { type: 'button', class: 'as-btn' }, t2(state.data.ai.deny, state.lang));
  yes.addEventListener('click', () => {
    state.consent = true;
    row.remove();
    callAI(state.pendingQuestion);
  });
  no.addEventListener('click', () => {
    row.remove();
    addMessage('bot', t2(state.data.ai.denied, state.lang), { chips: [sendChip()] });
  });
  row.append(yes, no);
  item.querySelector('.as-bubble').append(row);
  yes.focus();
  scrollLog();
}

async function callAI(question) {
  state.pendingQuestion = question;
  if (state.aiCalls >= AI_SESSION_LIMIT) return aiFallback();
  state.aiCalls += 1;
  showTyping();
  const started = Date.now();
  let reply = '';
  try {
    const messages = [...state.history.slice(-5), { role: 'user', content: question.slice(0, 500) }];
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    const r = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ messages }),
      signal: controller.signal,
    });
    clearTimeout(timer);
    if (!r.ok) throw new Error(`chat ${r.status}`);
    const body = await r.json();
    reply = typeof body.reply === 'string' ? body.reply.trim() : '';
    if (!reply || reply.length > 1500) throw new Error('bad reply');
  } catch {
    reply = '';
  }
  // Never faster than the normal pause, even if the provider answers at once.
  await sleep(Math.max(0, thinkMs(reply) - (Date.now() - started)));
  if (!reply) return aiFallback();
  state.history.push({ role: 'user', content: question.slice(0, 500) }, { role: 'assistant', content: reply.slice(0, 500) });
  addMessage('bot', reply, { badge: ui('aiBadge'), lang: isArabic(reply) ? 'ar' : 'en', chips: [sendChip()] });
}

function aiFallback() {
  addMessage('bot', t2(state.data.ai.fallback, state.lang), { chips: [sendChip()] });
}

/* ── asking ── */

/** The visitor's message appears at once. The answers come one at a time, in order, after a short pause. */
export function ask(question) {
  const text = String(question ?? '').trim().slice(0, 300);
  if (!text || !state.ready) return Promise.resolve();
  state.usedChips.add(norm(text));
  if (state.userMessages >= MESSAGE_SESSION_LIMIT) return Promise.resolve();
  state.userMessages += 1;

  addMessage('user', text);
  state.els.input.value = '';
  state.queue = state.queue.then(() => respond(text)).catch((error) => {
    console.error('assistant:', error);
    hideTyping();
  });
  return state.queue;
}

async function respond(text) {
  state.pendingQuestion = text;
  showTyping();
  const result = scoreIntents(state.compiled, text, state.page);
  state.lang = isArabic(text) || result.franco || looksFranco(text) ? 'ar' : 'en';

  // A short follow-up right after a project ("and the code?", "what technologies?", "the next one").
  if (state.context.project && result.kind !== 'decline') {
    const follow = detectFollowUp(state.compiled, text, result.kind === 'intent' ? result.score : 0);
    if (follow) {
      if (follow.franco) state.lang = 'ar';
      const answer = buildFollowUp(state.compiled, follow.kind, state.context.project, state.lang, state.page);
      await sleep(thinkMs(answer.text));
      state.context.project = answer.project || state.context.project;
      state.history.push({ role: 'user', content: text }, { role: 'assistant', content: answer.text.slice(0, 500) });
      return addMessage('bot', answer.text, { links: answer.links, chips: nextChips(state.lang) });
    }
  }

  if (result.kind === 'unknown') {
    const started = Date.now();
    if (state.consent && state.ai) return callAI(text);
    const ai = await probeAI();
    await sleep(Math.max(0, thinkMs(t2(state.data.unknown, state.lang)) - (Date.now() - started)));
    if (ai) return offerAI(text);
    return addMessage('bot', t2(state.data.unknown, state.lang), { chips: [sendChip()] });
  }

  const answer = buildAnswer(state.compiled, result, text, state.lang, state.page);
  await sleep(thinkMs(answer.text));
  if (answer.project) state.context.project = answer.project;
  else if (result.kind === 'intent' && !META.has(result.intent.id)) state.context.project = null;
  state.history.push({ role: 'user', content: text }, { role: 'assistant', content: answer.text.slice(0, 500) });
  const suggestions = answer.followUps.length ? answer.followUps : nextChips(state.lang);
  addMessage('bot', answer.text, { links: answer.links, chips: suggestions });
}

/* ── leave a message ── */

function showLeave({ prefill = '' } = {}) {
  if (prefill && !state.els.leaveMessage.value.trim()) state.els.leaveMessage.value = String(prefill).slice(0, 300);
  state.els.chat.hidden = true;
  state.els.leave.hidden = false;
  applyLeaveLabels();
  state.els.leaveName.focus();
}

function hideLeave({ focusInput = true } = {}) {
  state.els.leave.hidden = true;
  state.els.chat.hidden = false;
  if (focusInput) state.els.input.focus();
}

function applyLeaveLabels() {
  const e = state.els;
  e.leaveTitle.textContent = ui('leaveTitle');
  e.leaveNameLabel.textContent = ui('name');
  e.leaveEmailLabel.textContent = ui('email');
  e.leaveMessageLabel.textContent = ui('message');
  e.leaveSubmit.textContent = ui('submit');
  e.leaveCancel.textContent = ui('cancel');
  e.leaveFallback.textContent = ui('emailInstead');
  e.leaveNote.textContent = ui('leaveNote');
}

function leaveError(field, message) {
  const input = state.els[`leave${field}`];
  const err = state.els[`leave${field}Err`];
  if (message) {
    input.setAttribute('aria-invalid', 'true');
    input.setAttribute('aria-describedby', err.id);
    err.textContent = message;
    err.hidden = false;
  } else {
    input.removeAttribute('aria-invalid');
    input.removeAttribute('aria-describedby');
    err.textContent = '';
    err.hidden = true;
  }
  return !message;
}

async function submitLeave() {
  const e = state.els;
  const name = e.leaveName.value.trim();
  const email = e.leaveEmail.value.trim();
  const message = e.leaveMessage.value.trim();

  const okName = leaveError('Name', name ? '' : ui('needName'));
  const okEmail = leaveError('Email', /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) ? '' : ui('needEmail'));
  const okMessage = leaveError('Message', message ? '' : ui('needMessage'));
  if (!okName || !okEmail || !okMessage) {
    (!okName ? e.leaveName : !okEmail ? e.leaveEmail : e.leaveMessage).focus();
    return;
  }
  if (e.leaveHoney.value) {
    // Bots fill hidden fields. Pretend it worked, send nothing.
    return finishLeave(true);
  }

  e.leaveSubmit.disabled = true;
  e.leaveSubmit.setAttribute('aria-busy', 'true');
  e.leaveStatus.hidden = false;
  e.leaveStatus.textContent = ui('sending');

  const sender = window.PortfolioContact && window.PortfolioContact.send;
  const result = sender
    ? await sender({ name, email, subject: 'Message from the portfolio assistant', message, source: 'assistant' })
    : { ok: false, reason: 'network' };

  e.leaveSubmit.disabled = false;
  e.leaveSubmit.removeAttribute('aria-busy');

  if (result.ok) return finishLeave(true);

  const failText = result.reason === 'limit' ? ui('limit') : ui('sentFail');
  e.leaveStatus.textContent = failText;
  e.leaveStatus.classList.add('is-error');
  const mailto = `mailto:moustafa.mahmoudx7@gmail.com?subject=${encodeURIComponent('Message from the portfolio')}&body=${encodeURIComponent(message.slice(0, 1500))}`;
  e.leaveFallback.href = mailto;
  e.leaveFallback.hidden = false;
}

function finishLeave(ok) {
  const e = state.els;
  e.leaveStatus.hidden = true;
  e.leaveStatus.classList.remove('is-error');
  e.leaveStatus.textContent = '';
  e.leaveFallback.hidden = true;
  if (ok) {
    e.leaveName.value = '';
    e.leaveEmail.value = '';
    e.leaveMessage.value = '';
  }
  hideLeave({ focusInput: false });
  addMessage('bot', ui('sentOk'));
  e.input.focus();
}

/* ── open / close ── */

function closeDialog() {
  const d = state.els.dialog;
  if (d && d.open) d.close();
}

function bind() {
  const q = (id) => document.getElementById(id);
  state.els = {
    dialog: q('assistant'),
    title: q('as-title'),
    sub: q('as-sub'),
    log: q('as-log'),
    list: q('as-list'),
    leaveOpen: q('as-leave-open'),
    status: q('as-status'),
    chat: q('as-chat'),
    input: q('as-input'),
    send: q('as-send'),
    close: q('as-close'),
    leave: q('as-leave'),
    leaveTitle: q('as-leave-title'),
    leaveName: q('as-leave-name'),
    leaveNameErr: q('as-leave-name-err'),
    leaveNameLabel: q('as-leave-name-label'),
    leaveEmail: q('as-leave-email'),
    leaveEmailErr: q('as-leave-email-err'),
    leaveEmailLabel: q('as-leave-email-label'),
    leaveMessage: q('as-leave-message'),
    leaveMessageErr: q('as-leave-message-err'),
    leaveMessageLabel: q('as-leave-message-label'),
    leaveHoney: q('as-leave-honey'),
    leaveStatus: q('as-leave-status'),
    leaveFallback: q('as-leave-fallback'),
    leaveNote: q('as-leave-note'),
    leaveSubmit: q('as-leave-submit'),
    leaveCancel: q('as-leave-cancel'),
  };
  const e = state.els;

  // Click and Enter are handled directly (no <form>), so they also work in sandboxed iframes
  // that block form submission.
  e.send.addEventListener('click', () => ask(e.input.value));
  e.input.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && !ev.isComposing) {
      ev.preventDefault();
      ask(e.input.value);
    }
  });
  e.close.addEventListener('click', closeDialog);
  // Keep Tab and Shift+Tab inside the panel (the page behind is inert, this also stops focus
  // from leaving to the browser's own toolbar).
  e.dialog.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Tab') return;
    const items = [...e.dialog.querySelectorAll('button, a[href], input, textarea, [tabindex="0"]')].filter(
      (n) => !n.disabled && n.tabIndex >= 0 && n.getClientRects().length > 0 && !n.closest('[hidden], [aria-hidden="true"]')
    );
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (ev.shiftKey && document.activeElement === first) {
      ev.preventDefault();
      last.focus();
    } else if (!ev.shiftKey && document.activeElement === last) {
      ev.preventDefault();
      first.focus();
    }
  });
  e.leaveOpen.addEventListener('click', () => showLeave());
  e.leaveSubmit.addEventListener('click', submitLeave);
  e.leaveCancel.addEventListener('click', () => hideLeave());
  e.leave.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && ev.target instanceof HTMLInputElement && !ev.isComposing) {
      ev.preventDefault();
      submitLeave();
    }
  });
  // Click on the dim backdrop closes the dialog. Clicks on its own controls never do.
  e.dialog.addEventListener('click', (ev) => {
    if (ev.target !== e.dialog) return;
    const r = e.dialog.getBoundingClientRect();
    const inside = ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom;
    if (!inside) closeDialog();
  });
  e.dialog.addEventListener('close', () => {
    document.documentElement.classList.remove('as-open');
    const opener = state.opener;
    const visible = (n) => n && document.contains(n) && n.getClientRects().length > 0;
    const target = visible(opener) ? opener : document.getElementById('ham');
    if (visible(target)) target.focus();
  });
}

export async function open(opener) {
  state.opener = opener || document.activeElement;
  if (!state.ready) {
    state.data = await loadData();
    state.compiled = compile(state.data);
    bind();
    state.ready = true;
    const e = state.els;
    e.title.textContent = state.data.ui.en.title;
    e.sub.textContent = state.data.ui.en.sub;
    e.input.placeholder = state.data.ui.en.placeholder;
    e.send.setAttribute('aria-label', state.data.ui.en.send);
    e.close.setAttribute('aria-label', state.data.ui.en.close);
    e.leaveTitle.textContent = state.data.ui.en.leaveTitle;
    e.leaveOpen.textContent = state.data.ui.en.leave;
    addMessage('bot', state.data.ui.en.intro, { lang: 'en', chips: state.data.chips.en });
  }
  state.page = { projects: readProjects(), certificates: readCertificates() };
  const d = state.els.dialog;
  if (!d.open) {
    document.documentElement.classList.add('as-open');
    d.showModal();
  }
  state.els.input.focus();
  probeAI(); // find out quietly whether the optional AI function exists
}

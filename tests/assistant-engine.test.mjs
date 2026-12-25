// Unit tests for the matching engine in assistant.js (no browser needed).
// Run: node --test tests/assistant-engine.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { compile, scoreIntents, buildAnswer, buildFollowUp, detectFollowUp, skeleton, looksFranco, norm, isArabic, distance, safeHref } from '../assistant.js';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const raw = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/assistant.json'), 'utf8'));
const data = compile(raw);
const page = {
  projects: [
    { name: 'Furniture E-Commerce', summary: 'Emmable store.', tags: ['HTML5'], live: 'https://x.vercel.app/', source: 'https://github.com/a/b', live_status: true, keys: ['furniture', 'commerce'] },
    { name: 'Tawasol', summary: 'React platform.', tags: ['React.js'], live: 'https://t.vercel.app/', source: 'https://github.com/a/t', live_status: true, keys: ['tawasol'] },
    { name: 'Power BI Sales Dashboard', summary: 'Dash.', tags: ['Power BI'], source: 'https://github.com/a/p', live_status: false, keys: ['power', 'power bi'] },
  ],
  certificates: [
    { title: 'Web Development using React', issuer: 'Information Technology Institute (ITI)', date: 'x', keys: ['using', 'react', 'information', 'technology', 'institute', 'iti'] },
    { title: 'Introduction to SQL', issuer: 'DataCamp', date: 'y', keys: ['sql', 'datacamp'] },
  ],
};
const label = (r) => (r.kind === 'decline' ? 'DECLINE' : r.kind === 'unknown' ? 'UNKNOWN' : r.intent.id);

const CASES = [
  // English
  ['hi', 'greeting'], ['Hello, what are his skills?', 'skills'], ['what does mustafa do', 'about'], ['is he available for hire', 'availability'],
  ['how can i contact him', 'contact'], ['whats his email address', 'contact'], ['what is mustafas phone number', 'contact'], ['tell me about tawasol', 'projects'],
  ['how much experience does he have', 'experience'], ['does he speak russian', 'spoken'], ['which programming languages', 'skills'], ['where did he study', 'education'],
  ['download cv', 'cv'], ['do you have a game', 'game'], ['react?', 'skills'], ['depi training', 'experience'], ['where does he live', 'location'],
  // typos
  ['show me the projcts', 'projects'], ['serteficates', 'certificates'], ['his skils', 'skills'], ['is he avialable for hire', 'availability'], ['contcat', 'contact'],
  // personal
  ['how old is he', 'DECLINE'], ['what is his salary', 'DECLINE'], ['is he single', 'DECLINE'], ['is he married', 'DECLINE'],
  // unknown / off topic
  ['what is the weather', 'UNKNOWN'], ['what is your favorite food', 'UNKNOWN'], ['can you write code for me', 'UNKNOWN'], ['tell me a joke', 'UNKNOWN'],
  ['who won the world cup', 'UNKNOWN'], ['bitcoin price', 'UNKNOWN'], ['what is 2+2', 'UNKNOWN'], ['capital of france', 'UNKNOWN'], ['recipe for cake', 'UNKNOWN'], ['how are you', 'UNKNOWN'],
  // Arabic
  ['مرحبا', 'greeting'], ['ايه مهاراته؟', 'skills'], ['مشاريعه ايه', 'projects'], ['الشهادات', 'certificates'], ['ازاي اتواصل معاه', 'contact'], ['هو متاح للشغل؟', 'availability'],
  ['بيتكلم لغات ايه', 'spoken'], ['شهدات', 'certificates'], ['اين يدرس', 'education'], ['وين السيره الذاتيه', 'cv'], ['والمشاريع', 'projects'],
  ['كم عمره', 'DECLINE'], ['ما هو راتبه', 'DECLINE'],
  // Franco-Arabic (Arabic written with Latin letters and numbers)
  ['ezay atwasel m3ah', 'contact'], ['3ayez a3raf el mashari3', 'projects'], ['masharee3o eh', 'projects'], ['mashroo3at', 'projects'], ['shahadat', 'certificates'], ['sh7adat eh', 'certificates'],
  ['maharatoh eh', 'skills'], ['mota7 lel shoghl?', 'availability'], ['by3mel eh', 'about'], ['gam3a eh', 'education'], ['khebrat', 'experience'], ['lo3ba', 'game'],
  ['fen sakin', 'location'], ['sira zateya', 'cv'], ['shokran', 'thanks'], ['ahlan', 'greeting'], ['byt2kalem lo3at eh', 'spoken'], ['3omro kam', 'DECLINE'], ['mortabo kam', 'DECLINE'], ['metgawez?', 'DECLINE'],
  ['ezay a3mel sandwich', 'UNKNOWN'], ['meen ra2is amrika', 'UNKNOWN'], ['el ta2s ensharda', 'UNKNOWN'],
  ['كيف اصنع كعكة', 'UNKNOWN'], ['اعمللي كعكه', 'UNKNOWN'], ['مين رئيس امريكا', 'UNKNOWN'], ['ما هو الطقس اليوم', 'UNKNOWN'],
];
for (const [q, expected] of CASES) {
  test(`routes "${q}" to ${expected}`, () => assert.equal(label(scoreIntents(data, q, page)), expected));
}

test('Arabic normalisation: letters, marks, digits', () => {
  assert.equal(norm('أَهْلاً بِكُمْ'), 'اهلا بكم');
  assert.equal(norm('مدرسة'), 'مدرسه');
  assert.equal(norm('الشهادات ٢٠٢٦'), 'الشهادات 2026');
  assert.equal(norm('Hello, WORLD!!'), 'hello world');
  assert.ok(isArabic('ايه ده'));
  assert.ok(!isArabic('hello'));
  assert.ok(!isArabic('React Router و Supabase and Vite'), 'mixed text with more Latin letters counts as English');
});

test('typo distance counts a swap of two neighbours as one edit', () => {
  assert.equal(distance('contcat', 'contact', 1), 1);
  assert.equal(distance('projcts', 'projects', 1), 1);
  assert.ok(distance('hire', 'here', 1) <= 1);
  assert.ok(distance('kitten', 'sitting', 2) > 2);
});

test('answers: language follows the question, dynamic counts follow the page', () => {
  const en = buildAnswer(data, scoreIntents(data, 'projects', page), 'projects', 'en', page);
  assert.match(en.text, /3 projects/); assert.match(en.text, /2 of them have a live demo/); assert.equal(en.followUps.length, 3);
  const ar = buildAnswer(data, scoreIntents(data, 'مشاريع', page), 'مشاريع', 'ar', page);
  assert.match(ar.text, /3 مشاريع/);
  const one = buildAnswer(data, scoreIntents(data, 'tell me about tawasol', page), 'tell me about tawasol', 'en', page);
  assert.deepEqual(one.links.slice(0, 2).map((l) => l.href), ['https://t.vercel.app/', 'https://github.com/a/t']);
  const certs = buildAnswer(data, scoreIntents(data, 'sql certificate', page), 'sql certificate', 'en', page);
  assert.match(certs.text, /Introduction to SQL/); assert.ok(!certs.text.includes('Web Development using React'));
  const unknown = buildAnswer(data, scoreIntents(data, 'weather', page), 'weather', 'en', page);
  assert.equal(unknown.unknown, true);
});

test('only safe links are ever rendered', () => {
  for (const ok of ['#skills', 'https://github.com/x', 'mailto:moustafa.mahmoudx7@gmail.com', 'assets/Mustafa_Mahmoud_CV.pdf']) assert.ok(safeHref(ok), ok);
  for (const bad of ['javascript:alert(1)', 'data:text/html,x', 'http://insecure.example', '//evil.example', 'mailto:a@b.c?cc=x@y.z', '#a b', '../x.pdf', 'assets/x.exe', '', null, 42]) assert.ok(!safeHref(bad), String(bad));
});

test('every link in assistant.json is safe, and every intent has an English and an Arabic answer', () => {
  for (const intent of raw.intents) {
    assert.ok(intent.answer.en && intent.answer.ar, intent.id);
    for (const l of intent.links || []) assert.ok(safeHref(l.href), `${intent.id}: ${l.href}`);
  }
  for (const p of raw.projects) { for (const u of [p.live, p.source].filter(Boolean)) assert.ok(safeHref(u), u); }
});

test('copy rules: no long dashes and no filler words in what the assistant says', () => {
  const text = JSON.stringify([raw.ui, raw.intents.map((i) => i.answer), raw.unknown, raw.ai, raw.decline.answer]);
  assert.ok(!/[—–]/.test(text), 'long dashes');
  assert.ok(!/passionate|cutting-edge|innovative|seamless|leverage/i.test(text));
});

test('Franco-Arabic: consonant skeletons ignore how vowels are spelled', () => {
  assert.equal(skeleton('mashari3'), skeleton('masharee3'));
  assert.equal(skeleton('mashari3'), skeleton('mashro3'));
  assert.equal(skeleton('mashari3'), 'mshr3');
  assert.equal(skeleton('shahadat'), skeleton('shahaadat'));
  assert.equal(scoreIntents(data, 'ezay atwasel m3ah', page).franco, true, 'Franco questions are answered in Arabic');
  assert.equal(scoreIntents(data, 'how can i contact him', page).franco, false);
  assert.equal(scoreIntents(data, 'projects', page).franco, false);
});

test('follow-ups: short questions right after a project', () => {
  const kind = (q, best = 0) => { const f = detectFollowUp(data, q, best); return f && f.kind; };
  assert.equal(kind('and the code?'), 'code'); assert.equal(kind('where is the source code'), 'code'); assert.equal(kind('فين الكود'), 'code'); assert.equal(kind('kod'), 'code');
  assert.equal(kind('live demo'), 'live'); assert.equal(kind('link?'), 'live'); assert.equal(kind('رابط'), 'live');
  assert.equal(kind('what technologies'), 'tech'); assert.equal(kind('تقنيات'), 'tech');
  assert.equal(kind('tell me more'), 'more'); assert.equal(kind('اكتر'), 'more');
  assert.equal(kind('the next one'), 'next'); assert.equal(kind('التاني'), 'next'); assert.equal(kind('el tany'), 'next');
  assert.equal(kind('how can i contact him'), null); assert.equal(kind('what are his skills'), null);
  assert.equal(kind('can you tell me everything about his education and training please'), null, 'long questions are never follow-ups');
  assert.equal(kind('his github', 0), null, 'the profile question is not a project follow-up');
  assert.equal(kind('tell me about tawasol', 9), null, 'naming a project is a new question');
});

test('follow-up answers use the project that was just discussed', () => {
  const [furniture, tawasol, power] = page.projects;
  const code = buildFollowUp(data, 'code', tawasol, 'en', page);
  assert.match(code.text, /source code of Tawasol/); assert.deepEqual(code.links.map((l) => l.href), ['https://github.com/a/t']);
  const live = buildFollowUp(data, 'live', tawasol, 'en', page);
  assert.deepEqual(live.links.map((l) => l.href), ['https://t.vercel.app/']);
  const none = buildFollowUp(data, 'live', power, 'en', page);
  assert.match(none.text, /Power BI Sales Dashboard has no live demo/); assert.deepEqual(none.links.map((l) => l.href), ['https://github.com/a/p']);
  assert.match(buildFollowUp(data, 'tech', tawasol, 'en', page).text, /Tawasol is built with React\.js/);
  assert.match(buildFollowUp(data, 'more', furniture, 'en', page).text, /Emmable store\. Built with HTML5/);
  assert.equal(buildFollowUp(data, 'next', furniture, 'en', page).project.name, 'Tawasol');
  assert.equal(buildFollowUp(data, 'next', power, 'en', page).project.name, 'Furniture E-Commerce', 'the list wraps around');
  assert.match(buildFollowUp(data, 'code', tawasol, 'ar', page).text, /كود Tawasol/);
});

test('every intent has Franco keywords, and every follow-up has English and Arabic keywords', () => {
  assert.deepEqual(raw.intents.filter((i) => !(i.keywords.fr && i.keywords.fr.length)).map((i) => i.id), []);
  for (const [kind, spec] of Object.entries(raw.followups)) if (spec.keywords) assert.ok(spec.keywords.en.length && spec.keywords.ar.length && spec.keywords.fr.length, kind);
});

test('"where is the code" alone is not a location question', () => {
  assert.equal(label(scoreIntents(data, 'where is the code', page)), 'UNKNOWN');
  assert.equal(label(scoreIntents(data, 'where does he live', page)), 'location');
  assert.equal(label(scoreIntents(data, 'show me the source code', page)), 'github');
});

test('Franco detection: a number inside a word marks Arabic typed with Latin letters', () => {
  for (const yes of ['3ayez a3raf', 'mashari3', 'sh7adat eh', 'ezay a3mel sandwich']) assert.ok(looksFranco(yes), yes);
  for (const no of ['what is his salary', 'projects', 'hello there', 'what is 2+2']) assert.ok(!looksFranco(no), no);
});

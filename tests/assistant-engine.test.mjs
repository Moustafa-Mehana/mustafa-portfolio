// Unit tests for the matching engine in assistant.js (no browser needed).
// Run: node --test tests/assistant-engine.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { compile, scoreIntents, buildAnswer, norm, isArabic, distance, safeHref } from '../assistant.js';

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

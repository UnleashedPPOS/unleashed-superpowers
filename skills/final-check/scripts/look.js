#!/usr/bin/env node
// Use a live screen like a person would, at phone and desktop width, and say what is wrong with it.
//
//   node look.js <url> <outDir> --see "Export" [--see ...] [--fill "Email=a@b.c"] [--tap "Export" --then "Export ready"]
//                [--login state.json] [--test-data]
//
// --see    words the founder asked for; they must be visible on the opened page. At least one is needed.
// --tap    press this button or link, then --then must newly appear. Steps run in order, once at EACH width.
// --login  a saved Playwright sign-in (storageState) for a test account. Never put a password in a command.
// --test-data  allows taps that look like sending, paying, booking, saving or deleting. Only for a test account with test data.
//
// Writes <outDir>/phone.png, desktop.png, one picture after each tap, and look.json.
// Exit 0 nothing found, 1 something is wrong, 2 could not look. "Nothing found" is not a yes: open the pictures.
const fs = require('fs');
const path = require('path');

const WIDTHS = [
  ['phone', { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }],
  ['desktop', { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 }],
];
const FIRST_SIGN_MS = 1000; // a tap must show some change by then (a spinner counts)
const RESULT_MS = 5000; // and the result by then
const WAIT_MS = 10000;
// Anything that sends, spends, books, agrees, saves or deletes. Judged on the words given AND on the button really found.
const RISKY = new RegExp(`\\b(${[
  'send|post|publish|submit|share|reply|comment|invite|follow|like|vote|upload',
  'pay|buy|purchase|check ?out|donate|transfer|withdraw|deposit|refund|redeem|upgrade|downgrade|renew|place|order(?! (history|details|status|summary|by)\\b)',
  'book|reserve|apply|enrol|enroll|register|join|subscribe|unsubscribe|sign ?up|start (my |your |a )?(free )?(trial|plan)',
  'accept|agree|consent|allow|approve|reject|decline|confirm|authori[sz]e|ok|yes',
  'add|create|save|update|change|import|enable|disable|install|connect|disconnect|log ?out|sign ?out',
  'message|e-?mail (me|us|them|him|her)|call (now|me|us|them)|hire|bid|claim|finish|proceed|go',
  'delete|remove|erase|clear|reset|revoke|deactivate|cancel(?!\\s*$)|(close|end|leave) (my |your |the |this )?\\w+',
].join('|')})\\b`, 'i');
const refuse = (name) => new Error(`"${name}" may send, spend, change or delete. Use a test account with --test-data, or leave it out and say so`);

function readArgs(argv) {
  const o = { see: [], steps: [], login: null, testData: false, rest: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--test-data') { o.testData = true; continue; }
    if (!a.startsWith('--')) { o.rest.push(a); continue; }
    const v = argv[++i];
    if (v === undefined || !v.trim()) throw new Error(`${a} needs a value`);
    if (a === '--see') o.see.push(v);
    else if (a === '--login') o.login = v;
    else if (a === '--fill') {
      const at = v.indexOf('=');
      if (at < 1) throw new Error('--fill needs "Label=value"');
      o.steps.push({ fill: v.slice(0, at), value: v.slice(at + 1) });
    } else if (a === '--tap') o.steps.push({ tap: v });
    else if (a === '--then') {
      const last = o.steps[o.steps.length - 1];
      if (!last || !last.tap || last.then) throw new Error('--then must follow a --tap');
      last.then = v;
    } else throw new Error(`unknown option ${a}`);
  }
  if (o.rest.length !== 2) throw new Error('give a url and a folder for the pictures');
  if (!o.see.length) throw new Error('give at least one --see: the words that prove the asked-for thing is on');
  for (const s of o.steps) {
    if (!s.tap) continue;
    if (!s.then) throw new Error(`--tap "${s.tap}" needs a --then: what should appear`);
    if (RISKY.test(s.tap) && !o.testData) throw refuse(s.tap);
  }
  [o.url, o.out] = o.rest;
  return o;
}

// Runs inside the page. Returns plain sentences.
function inspect() {
  const found = [];
  const add = (kind, what) => { if (!found.some((f) => f.kind === kind && f.what === what)) found.push({ kind, what }); };
  const short = (s) => { const t = s.replace(/\s+/g, ' ').trim(); return t.length > 60 ? `${t.slice(0, 57)}...` : t; };
  const shown = (el) => el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const clear = (c) => c === 'transparent' || /,\s*0\)$/.test(c) || /\/\s*0\)$/.test(c);
  const painted = (cs) => !clear(cs.backgroundColor) || cs.backgroundImage !== 'none' || cs.boxShadow !== 'none'
    || (parseFloat(cs.borderRightWidth) > 0 && cs.borderRightStyle !== 'none' && !clear(cs.borderRightColor));
  const clips = (v) => v === 'hidden' || v === 'clip';
  const scrolls = (v) => v === 'auto' || v === 'scroll';
  const seen = [];

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.data;
    const parent = node.parentElement;
    if (!text.trim() || !parent || parent.closest('script,style,noscript,template,option,textarea') || !shown(parent)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const lines = [...range.getClientRects()].filter((r) => r.width > 0.5 && r.height > 0.5);
    if (!lines.length) continue;

    let hiddenOnPurpose = false, cut = null, spill = null, boxed = false, scrollX = false, scrollY = false, floated = false;
    let skipStatic = false;
    for (let el = parent; el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
      const cs = getComputedStyle(el);
      if (skipStatic && cs.position === 'static') continue; // an absolute child is not clipped by a static parent
      skipStatic = false;
      const outer = el.getBoundingClientRect();
      const box = cs.display === 'inline' ? outer : {
        left: outer.left + el.clientLeft, top: outer.top + el.clientTop,
        right: outer.left + el.clientLeft + el.clientWidth, bottom: outer.top + el.clientTop + el.clientHeight,
      };
      const w = box.right - box.left, h = box.bottom - box.top;
      const cx = cs.display !== 'inline' && clips(cs.overflowX), cy = cs.display !== 'inline' && clips(cs.overflowY);
      if (((cx && w <= 2) || (cy && h <= 2)) || /inset\((50|100)%/.test(cs.clipPath) || /rect\((0|1)px,? (0|1)px,? (0|1)px,? (0|1)px\)/.test(cs.clip)) {
        hiddenOnPurpose = true; break; // screen-reader-only words, closed accordions
      }
      const inX = (r) => r.right > box.left + 1 && r.left < box.right - 1;
      const inY = (r) => r.bottom > box.top + 1 && r.top < box.bottom - 1;
      const lostY = (r) => Math.max(r.bottom - box.bottom, box.top - r.top) > r.height * 0.35;
      if ((cx && !scrollX && !lines.some(inX)) || (cy && !scrollY && !lines.some(inY))) { hiddenOnPurpose = true; break; }
      if (cx && !scrollX && lines.some((r) => inX(r) && (r.right > box.right + 2 || r.left < box.left - 2))) cut = cut || 'sideways';
      if (cy && !scrollY && lines.some(lostY)) cut = cut || 'at the top or bottom';
      if (!boxed && !floated && !cx && !cy && painted(cs) && !scrolls(cs.overflowX) && !scrolls(cs.overflowY)) {
        boxed = true;
        if (lines.some((r) => r.right > outer.right + 2 || r.left < outer.left - 2 || r.bottom - outer.bottom > r.height * 0.35)) spill = el;
      }
      if (scrolls(cs.overflowX)) scrollX = true;
      if (scrolls(cs.overflowY)) scrollY = true;
      if (cs.position === 'fixed') { scrollX = false; floated = true; break; }
      if (cs.position === 'absolute') { skipStatic = true; floated = true; }
    }
    if (hiddenOnPurpose) continue;
    const vw = document.documentElement.clientWidth;
    if (!scrollX && lines.every((r) => r.left >= vw || r.right <= 0)) continue; // a closed drawer
    seen.push(text);
    if (cut) add('cut-off words', `"${short(text)}" is cut off ${cut}`);
    else if (!scrollX && lines.some((r) => r.left < vw && r.right > vw + 2)) add('cut-off words', `"${short(text)}" runs off the right edge of the screen`);
    else if (spill) add('cut-off words', `"${short(text)}" spills out of its box`);

    if (lines.length > 1 && getComputedStyle(parent).hyphens !== 'auto') {
      for (const m of text.matchAll(/\p{Script=Latin}{3,20}/gu)) {
        range.setStart(node, m.index);
        range.setEnd(node, m.index + m[0].length);
        const tops = new Set([...range.getClientRects()].filter((r) => r.width > 0.5).map((r) => Math.round(r.top)));
        if (tops.size > 1) add('cut-off words', `the word "${m[0]}" is split over two lines`);
      }
    }
    const junk = text.match(/\bundefined\b|\bNaN\b|\[object Object\]|\{\{[^}]*\}\}|lorem ipsum/i);
    if (junk) add('broken words', `"${short(text)}" shows ${junk[0]}`);
  }

  const pen = document.createElement('canvas').getContext('2d');
  for (const el of document.querySelectorAll('input,select')) { // their words are not text nodes
    if (!shown(el) || /^(hidden|password|range|color|file|image|checkbox|radio)$/.test(el.type)) continue;
    const button = /^(submit|button|reset)$/.test(el.type);
    const said = el.tagName === 'SELECT' ? (el.selectedOptions[0] || {}).text : button ? el.value : !el.value && el.placeholder;
    if (!said) continue;
    const cs = getComputedStyle(el);
    pen.font = cs.font;
    pen.letterSpacing = cs.letterSpacing === 'normal' ? '0px' : cs.letterSpacing;
    const room = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (room > 2 && pen.measureText(said).width > room + 2) add('cut-off words', `"${short(said)}" is cut off sideways`);
  }

  const kindOf = (el) => el.tagName === 'BUTTON' ? 'BUTTON' : `${el.tagName}|${[...el.classList].filter((c) => !/active|selected|current|^is-/.test(c)).sort().join(' ')}`;
  for (const parent of document.body.querySelectorAll('*')) {
    if (parent.children.length < 2 || parent.closest('svg,table,head')) continue;
    const groups = new Map();
    for (const el of parent.children) {
      if (!el.innerText || !el.innerText.trim() || !shown(el) || !painted(getComputedStyle(el))) continue;
      const k = kindOf(el);
      groups.set(k, [...(groups.get(k) || []), el]);
    }
    for (const els of groups.values()) {
      const left = els.map((el) => ({ el, r: el.getBoundingClientRect() })).filter((b) => b.r.height > 4);
      while (left.length > 1) {
        const first = left.shift();
        const row = [first];
        for (let i = left.length - 1; i >= 0; i--) {
          const o = Math.min(first.r.bottom, left[i].r.bottom) - Math.max(first.r.top, left[i].r.top);
          if (o >= Math.min(first.r.height, left[i].r.height) / 2) row.push(...left.splice(i, 1));
        }
        const hs = row.sort((a, b) => a.r.left - b.r.left).map((b) => Math.round(b.r.height));
        if (Math.max(...hs) - Math.min(...hs) > 2) add('uneven boxes', `boxes in one row have different heights (${hs.join(', ')} px), starting with "${short(first.el.innerText)}"`);
      }
    }
  }

  for (const img of document.images) {
    if (shown(img) && img.complete && !img.naturalWidth && img.currentSrc) add('broken picture', `a picture does not load${img.alt ? `: "${short(img.alt)}"` : ''}`);
  }
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth + 2) add('sideways scroll', 'the whole page scrolls sideways');
  return found;
}

// Words a person can read: visible text plus the names of icon buttons and empty boxes.
const words = (page) => page.evaluate(() => {
  const ok = (el) => el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const names = [...document.querySelectorAll('[aria-label],[placeholder],input[type=submit],input[type=button]')].filter(ok)
    .map((el) => el.getAttribute('aria-label') || el.placeholder || el.value || '');
  const dim = [...document.querySelectorAll('*')].filter((el) => getComputedStyle(el).opacity === '0' && el.innerText).map((el) => el.innerText);
  let text = document.body ? document.body.innerText : '';
  for (const d of dim) text = text.replace(d, ' '); // see-through words are not on the screen
  return [text, ...names].join('\n');
});
const flat = (s) => s.replace(/\s+/g, ' ').trim().toLowerCase();
const has = (text, want) => flat(text).includes(flat(want));

async function waitFor(page, test, ms) {
  const start = Date.now();
  for (;;) {
    try { if (test(await words(page), page.url())) return Date.now() - start; } catch (e) { if (page.isClosed()) throw e; } // mid-navigation
    if (Date.now() - start > ms) return null;
    await page.waitForTimeout(50);
  }
}

async function findTap(page, name) {
  for (const role of ['button', 'link', 'tab', 'menuitem', 'checkbox', 'switch', 'radio']) {
    for (const exact of [true, false]) {
      for (const one of await page.getByRole(role, { name, exact }).all()) if (await one.isVisible()) return one;
    }
  }
  for (const one of await page.getByText(name).all()) if (await one.isVisible()) return one;
  return null;
}

// What the thing about to be pressed calls itself: "table" may have found "Book table".
const pressed = (target) => target.evaluate((el) => {
  const b = el.closest('button,a,label,input,summary,[role]') || el;
  const name = [b.innerText, b.getAttribute('aria-label'), b.value, b.title].filter((x) => typeof x === 'string').join(' ').replace(/\s+/g, ' ').trim();
  const sends = b.form && b.form.method === 'post' && /^(submit|image)$/.test(b.type);
  return { name: name.slice(0, 200), sends };
});

async function lookAt(browser, o, name, device) {
  const context = await browser.newContext({ ...device, reducedMotion: 'reduce', ...(o.login ? { storageState: o.login } : {}) });
  const page = await context.newPage();
  const found = [], pictures = [], taps = [];
  const add = (kind, what) => { if (!found.some((f) => f.kind === kind && f.what === what)) found.push({ kind, what }); };
  page.on('pageerror', (e) => add('page error', String(e.message).slice(0, 200)));
  const shot = async (label) => {
    const file = path.join(o.out, `${label}.png`);
    await page.screenshot({ path: file, fullPage: true, animations: 'disabled' });
    pictures.push(file);
    for (const f of await page.evaluate(inspect)) add(f.kind, f.what);
  };
  try {
    const res = await page.goto(o.url, { waitUntil: 'load', timeout: 45000 });
    if (res && res.status() >= 400) add('page error', `the page answered ${res.status()}`);
    await page.waitForLoadState('networkidle', { timeout: 3000 }).catch(() => {});
    for (const want of o.see) if (await waitFor(page, (t) => has(t, want), WAIT_MS) === null) add('not there', `"${want}" is not on the screen`);
    await page.evaluate(async () => { // wake pictures that load on scroll
      for (let y = 0; y < Math.min(document.body.scrollHeight, 20000); y += 600) { scrollTo(0, y); await new Promise((r) => setTimeout(r, 30)); }
      scrollTo(0, 0);
      await document.fonts.ready;
    });
    await page.waitForTimeout(200);
    await shot(name);
    let n = 0;
    for (const s of o.steps) {
      if (s.fill) {
        const field = page.getByLabel(s.fill).or(page.getByPlaceholder(s.fill)).first();
        try { await field.fill(s.value, { timeout: 5000 }); } catch { add('dead button', `could not type into "${s.fill}"`); break; }
        continue;
      }
      const target = await findTap(page, s.tap);
      if (!target) { add('not there', `there is no "${s.tap}" to press`); break; }
      const button = await pressed(target);
      if (!o.testData && (button.sends || RISKY.test(button.name))) throw refuse(button.name || s.tap);
      const before = await words(page), url = page.url();
      if (has(before, s.then)) throw new Error(`"${s.then}" was already on the screen before pressing "${s.tap}", so it proves nothing`);
      const start = Date.now();
      try { await target.click({ timeout: 5000 }); } catch { add('dead button', `"${s.tap}" cannot be pressed (covered or switched off)`); break; }
      const sign = await waitFor(page, (t, u) => t !== before || u !== url, WAIT_MS);
      const signMs = Date.now() - start;
      const result = sign === null ? null : await waitFor(page, (t) => has(t, s.then), WAIT_MS);
      const resultMs = Date.now() - start;
      taps.push({ tap: s.tap, then: s.then, first_sign_ms: sign === null ? null : signMs, result_ms: result === null ? null : resultMs });
      await shot(`${name}-after-tap-${++n}`);
      if (sign === null) { add('dead button', `pressing "${s.tap}" does nothing`); break; }
      if (result === null) { add('dead button', `pressing "${s.tap}" never shows "${s.then}"`); break; }
      if (signMs > FIRST_SIGN_MS) add('slow button', `"${s.tap}" shows no sign of life for ${(signMs / 1000).toFixed(1)} seconds`);
      else if (resultMs > RESULT_MS) add('slow button', `"${s.tap}" takes ${(resultMs / 1000).toFixed(1)} seconds`);
    }
  } finally {
    await context.close();
  }
  return { width: name, found, taps, pictures };
}

(async () => {
  const o = readArgs(process.argv.slice(2));
  fs.mkdirSync(o.out, { recursive: true });
  const { chromium } = require(require.resolve('playwright', { paths: [__dirname, process.cwd()] })); // the project's own copy will do
  const browser = await chromium.launch();
  let views;
  try { views = await Promise.all(WIDTHS.map(([name, device]) => lookAt(browser, o, name, device))); } finally { await browser.close(); }
  const clean = views.every((v) => !v.found.length);
  fs.writeFileSync(path.join(o.out, 'look.json'), JSON.stringify({ url: o.url, see: o.see, clean, views }, null, 1));
  for (const v of views) for (const f of v.found) console.log(`${v.width}: ${f.kind}: ${f.what}`);
  for (const v of views) for (const t of v.taps) console.log(`${v.width}: pressed "${t.tap}": result ${t.result_ms === null ? 'never came' : `in ${t.result_ms} ms`}`);
  console.log(clean ? 'Nothing found. Now open the pictures:' : 'Something is wrong. Pictures:');
  for (const v of views) for (const p of v.pictures) console.log(`  ${p}`);
  process.exitCode = clean ? 0 : 1;
})().catch((e) => { console.error(`Could not look: ${e.message.split('\n')[0]}`); process.exitCode = 2; });

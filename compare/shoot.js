// node shoot.js <oldUrl> <newUrl> <outDir>: screenshots, marked differences and page facts at two widths.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const WIDTHS = [['phone', 390, 844], ['desktop', 1280, 800]];

async function shoot(browser, url, width, height, file) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1, reducedMotion: 'reduce' });
  const page = await context.newPage();
  // Local files stay offline, so a comparison never touches live services.
  if (url.startsWith('file:')) await page.route(/^(https?|wss?):/, (r) => r.abort());
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e.message)));
  const res = await page.goto(url, { waitUntil: 'load', timeout: 45000 });
  if (res && res.status() >= 400) errors.push(`page answered ${res.status()}`);
  await page.waitForTimeout(500);
  await page.screenshot({ path: file, fullPage: true, animations: 'disabled' });
  const facts = await page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
    text: (document.body ? document.body.innerText : '').split('\n').map((l) => l.trim()).filter(Boolean),
  }));
  await context.close();
  return { ...facts, errors };
}

async function mark(page, oldFile, newFile) {
  const url = (f) => `data:image/png;base64,${fs.readFileSync(f).toString('base64')}`;
  return page.evaluate(async ([a, b]) => {
    const load = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
    const [x, y] = [await load(a), await load(b)];
    const w = Math.max(x.width, y.width), h = Math.max(x.height, y.height);
    const draw = (img) => {
      const c = document.createElement('canvas'); c.width = w; c.height = h;
      const g = c.getContext('2d'); g.drawImage(img, 0, 0);
      return { c, g, d: g.getImageData(0, 0, w, h).data };
    };
    const p = draw(x), q = draw(y), cell = 8, hits = [];
    let changed = 0;
    for (let cy = 0; cy < h; cy += cell) for (let cx = 0; cx < w; cx += cell) {
      let n = 0;
      for (let j = cy; j < Math.min(cy + cell, h); j++) for (let i = cx; i < Math.min(cx + cell, w); i++) {
        const k = (j * w + i) * 4;
        if (Math.abs(p.d[k] - q.d[k]) + Math.abs(p.d[k + 1] - q.d[k + 1]) + Math.abs(p.d[k + 2] - q.d[k + 2]) + Math.abs(p.d[k + 3] - q.d[k + 3]) > 24) n++;
      }
      if (n) { changed += n; hits.push([cx, cy]); }
    }
    q.g.fillStyle = 'rgba(230,0,0,0.35)';
    for (const [cx, cy] of hits) q.g.fillRect(cx, cy, cell, cell);
    const pct = changed ? Math.max(0.01, Math.round((10000 * changed) / (w * h)) / 100) : 0;
    return { pct, png: q.c.toDataURL('image/png').split(',')[1] };
  }, [url(oldFile), url(newFile)]);
}

(async () => {
  const [oldUrl, newUrl, out] = process.argv.slice(2);
  const browser = await chromium.launch();
  try {
    const views = [];
    for (const [name, width, height] of WIDTHS) {
      const file = (s) => path.join(out, `${name}-${s}.png`);
      const old = await shoot(browser, oldUrl, width, height, file('old'));
      const nw = await shoot(browser, newUrl, width, height, file('new'));
      const page = await browser.newPage();
      const { pct, png } = await mark(page, file('old'), file('new'));
      await page.close();
      fs.writeFileSync(file('marked'), Buffer.from(png, 'base64'));
      views.push({ name, width, changed_pct: pct, old, new: nw });
    }
    fs.writeFileSync(path.join(out, 'views.json'), JSON.stringify(views));
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e.stack || e.message); process.exit(1); });

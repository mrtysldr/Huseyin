import http from 'http';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import puppeteer from 'puppeteer-core';

const root = path.dirname(fileURLToPath(import.meta.url));
const types = { '.html': 'text/html', '.js': 'text/javascript', '.jpg': 'image/jpeg' };
const server = http.createServer((req, res) => {
  const p = path.join(root, decodeURIComponent(req.url.split('?')[0]).replace(/^\/$/, '/index.html'));
  fs.readFile(p, (e, d) => { if (e) { res.writeHead(404); res.end(); } else { res.writeHead(200, { 'Content-Type': types[path.extname(p)] || 'application/octet-stream' }); res.end(d); } });
}).listen(8123);

const FPS = 30, DUR = 26;
const mode = process.argv[2] || 'all';
const outDir = path.join(root, 'frames'); fs.mkdirSync(outDir, { recursive: true });
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: 'new', args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage();
await page.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
page.on('console', m => console.log('page:', m.text())); page.on('pageerror', e => console.log('pageerror:', e.message));
await page.goto('http://localhost:8123/');
await page.evaluate(() => window.ready);
if (mode === 'test') {
  for (const t of process.argv.slice(3).map(Number)) { await page.evaluate(t => window.renderFrame(t), t); await page.screenshot({ path: path.join(outDir, `test_${t}.jpg`), type: 'jpeg', quality: 90 }); console.log('test', t); }
} else {
  const n = FPS * DUR;
  for (let i = 0; i < n; i++) {
    await page.evaluate(t => window.renderFrame(t), i / FPS);
    await page.screenshot({ path: path.join(outDir, `f_${String(i).padStart(4, '0')}.jpg`), type: 'jpeg', quality: 92 });
    if (i % 30 === 0) console.log('frame', i, '/', n);
  }
}
await browser.close(); server.close();

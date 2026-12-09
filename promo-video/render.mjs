/**
 * Deterministic Playwright Chromium frame renderer for EasyPly SaaS Product Presentation.
 * Modes:
 *   node render.mjs probe          -> renders 10 keyframe stills + poster
 *   node render.mjs full [workers] -> renders all 1140 frames in parallel (30fps x 38s)
 */
import http from 'http';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { createRequire } from 'module';

const require = createRequire(import.meta.url);
const { chromium } = require('/Users/nouroudine/.nvm/versions/node/v22.18.0/lib/node_modules/playwright');

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.join(__dirname, 'out');
const FRAMES_DIR = path.join(OUT_DIR, 'frames');
const PROBE_DIR = path.join(OUT_DIR, 'probe');
const HTML_PATH = path.join(__dirname, 'easyply_ad.html');

fs.mkdirSync(FRAMES_DIR, { recursive: true });
fs.mkdirSync(PROBE_DIR, { recursive: true });

function startServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(fs.readFileSync(HTML_PATH));
    });
    server.listen(0, '127.0.0.1', () => {
      resolve({ server, port: server.address().port });
    });
  });
}

async function launchDeterministicBrowser() {
  return chromium.launch({
    headless: true,
    args: [
      '--deterministic-mode',
      '--run-all-compositor-stages-before-draw',
      '--disable-threaded-animation',
      '--disable-checker-imaging',
      '--font-render-hinting=none',
      '--force-color-profile=srgb',
    ],
  });
}

async function openReadyPage(browser, url) {
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForFunction(() => window.__ready === true, { timeout: 15000 });
  return { context, page };
}

async function renderFrameAt(page, t, outPath) {
  await page.evaluate(
    (time) => new Promise((resolve) => {
      window.seek(time);
      requestAnimationFrame(() => requestAnimationFrame(resolve));
    }),
    t
  );
  await page.screenshot({ path: outPath, type: 'png' });
}

const mode = process.argv[2] || 'probe';
const { server, port } = await startServer();
const url = `http://127.0.0.1:${port}/`;

try {
  const browser = await launchDeterministicBrowser();
  if (mode === 'probe') {
    const { context, page } = await openReadyPage(browser, url);
    const probes = [
      ['01_hook.png', 2.8],
      ['02_discover_all_fields.png', 7.2],
      ['03_discover_saved.png', 9.8],
      ['04_offer_capture.png', 15.2],
      ['05_cv_autofill.png', 21.2],
      ['06_cv_a4_editorial.png', 26.2],
      ['07_cv_a4_modern.png', 27.4],
      ['08_cv_a4_dense_latex.png', 28.9],
      ['09_ats_cover_pitch.png', 34.8],
      ['10_pipeline_dropped.png', 40.5],
      ['11_light_dark_obsidian.png', 44.3],
      ['12_brand_end.png', 50.2],
    ];
    for (const [name, t] of probes) {
      await renderFrameAt(page, t, path.join(PROBE_DIR, name));
      console.log(`Probed ${name} @ t=${t}s`);
    }
    await renderFrameAt(page, 50.2, path.join(OUT_DIR, 'poster.png'));
    await context.close();
  } else {
    const workers = Number(process.argv[3] || 6);
    const totalFrames = 52 * 30; // 1560 frames (52.0s @ 30fps)
    const chunkSize = Math.ceil(totalFrames / workers);
    const t0 = Date.now();
    await Promise.all(
      Array.from({ length: workers }, async (_, w) => {
        const start = w * chunkSize;
        const end = Math.min(totalFrames, start + chunkSize);
        if (start >= end) return;
        const { context, page } = await openReadyPage(browser, url);
        for (let f = start; f < end; f++) {
          const fname = `f${String(f).padStart(5, '0')}.png`;
          await renderFrameAt(page, f / 30, path.join(FRAMES_DIR, fname));
          if ((f - start) % 60 === 0) {
            console.log(`[worker ${w}] frame ${f}/${end - 1}`);
          }
        }
        await context.close();
      })
    );
    console.log(`Rendered ${totalFrames} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
  }
  await browser.close();
} finally {
  server.close();
}

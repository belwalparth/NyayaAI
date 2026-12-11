/** Reproducible documentation-only export. Uses Mermaid CLI + existing Chrome. */
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');
const helper = path.join(root, '.cache/architecture-renderer/node_modules/@mermaid-js/mermaid-cli');
const require = createRequire(path.join(helper, 'package.json'));
const { default: puppeteer } = await import(pathToFileURL(require.resolve('puppeteer')).href);
const meta = JSON.parse(await fs.readFile(path.join(helper, 'package.json'), 'utf8'));
const cache = path.join(root, '.cache/architecture-renderer');
await fs.mkdir(cache, { recursive: true });
const candidates = [process.env.CHROME_PATH, 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].filter(Boolean);
let executablePath;
for (const candidate of candidates) {
  try { await fs.access(candidate); executablePath = candidate; break; } catch { /* Try next local browser. */ }
}
if (!executablePath) throw new Error('Set CHROME_PATH to an installed Chrome/Chromium executable.');
const browserOptions = { executablePath, headless: true, args: ['--disable-dev-shm-usage'] };
const browserConfig = path.join(cache, 'puppeteer.json');
await fs.writeFile(browserConfig, JSON.stringify(browserOptions));
const corePath = path.join(cache, 'architecture-core.svg');
const cli = path.join(helper, typeof meta.bin === 'string' ? meta.bin : meta.bin.mmdc);
const run = spawnSync(process.execPath, [cli, '-i', path.join(here, 'nyayaai-architecture.mmd'),
  '-o', corePath, '-c', path.join(here, 'mermaid-config.json'), '-p', browserConfig,
  '-b', 'transparent', '--size', '2400', '--no-font-embed'], { cwd: root, encoding: 'utf8', windowsHide: true });
if (run.status !== 0) throw new Error(`Mermaid export failed:\n${run.stdout}\n${run.stderr}`);
const core = await fs.readFile(corePath, 'utf8');
const viewBox = core.match(/\bviewBox="([^"]+)"/)?.[1];
const id = core.match(/<svg[^>]*\bid="([^"]+)"/)?.[1];
if (!viewBox || !id) throw new Error('Unexpected Mermaid SVG output.');
const body = core.slice(core.indexOf('>') + 1, core.lastIndexOf('</svg>'));
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-labelledby="title description">
<title id="title">NyayaAI - implemented RAG architecture</title>
<desc id="description">Offline curated source ingestion, PDF and HTML parsing, parent-child chunking, OpenAI embeddings and PostgreSQL with pgvector. Online Next.js and FastAPI inference uses exact vector retrieval, complete parent context, existing context expansion, OpenAI generation and source-span citation validation. Production uses Vercel, Docker on Render and Neon; local development uses Docker Compose.</desc>
<rect width="1920" height="1080" fill="#182c35"/>
<rect x="72" y="57" width="5" height="124" rx="2.5" fill="#a47735"/>
<g transform="translate(100 64) scale(2.2)" fill="none" stroke="#e0d2ac" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
<path d="M12 3v18M5 21h14M4 7h16M5 7l-4 7h8L5 7Zm14 0-4 7h8l-4-7Z"/><path d="M1 14c1 4 7 4 8 0m6 0c1 4 7 4 8 0"/></g>
<text x="171" y="113" fill="#f8f6f0" font-family="Georgia, serif" font-size="64">NyayaAI</text>
<text x="104" y="162" fill="#e0e3dc" font-family="Arial, Helvetica, sans-serif" font-size="27">From official legal sources to citation-grounded answers.</text>
<text x="1848" y="83" text-anchor="end" fill="#d3b57b" font-family="Arial, Helvetica, sans-serif" font-size="19" letter-spacing="2.5">IMPLEMENTED ARCHITECTURE</text>
<text x="1848" y="116" text-anchor="end" fill="#b8c3c2" font-family="Arial, Helvetica, sans-serif" font-size="20">Plain Python RAG · source-span citations</text>
<line x1="72" y1="203" x2="1848" y2="203" stroke="#48616a"/>
<svg id="${id}" x="62" y="228" width="1796" height="636" viewBox="${viewBox}" preserveAspectRatio="xMidYMid meet">${body}</svg>
<line x1="72" y1="888" x2="1848" y2="888" stroke="#48616a"/>
<text x="72" y="930" fill="#d3b57b" font-family="Arial, Helvetica, sans-serif" font-size="18" letter-spacing="2">DEPLOYMENT</text>
<text x="252" y="930" fill="#f8f6f0" font-family="Arial, Helvetica, sans-serif" font-size="23">Vercel: Next.js   ·   Render: FastAPI in Docker   ·   Neon: PostgreSQL + pgvector</text>
<text x="72" y="971" fill="#bdc9c7" font-family="Arial, Helvetica, sans-serif" font-size="22">Local development: Docker Compose runs Next.js, FastAPI and PostgreSQL.</text>
<text x="72" y="1031" fill="#e0d2ac" font-family="Arial, Helvetica, sans-serif" font-size="20">Citation validation checks traceability, not independent legal correctness.</text>
<text x="1848" y="1031" text-anchor="end" fill="#bdc9c7" font-family="Arial, Helvetica, sans-serif" font-size="19">github.com/belwalparth/NyayaAI</text>
</svg>`;
const svgPath = path.join(here, 'nyayaai-architecture.svg');
const pngPath = path.join(here, 'nyayaai-architecture.png');
await fs.writeFile(svgPath, svg);
const browser = await puppeteer.launch(browserOptions);
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 2 });
  await page.setContent(`<!doctype html><html><head><style>html,body{margin:0;width:1920px;height:1080px;overflow:hidden;background:#182c35}svg{display:block}</style></head><body>${svg}</body></html>`);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: pngPath, type: 'png', clip: { x: 0, y: 0, width: 1920, height: 1080 } });
} finally {
  await browser.close();
}
console.log(JSON.stringify({ mermaidCLI: meta.version, svg: svgPath, png: pngPath, pngPixels: [3840, 2160], aspectRatio: '16:9' }));

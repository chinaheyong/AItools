#!/usr/bin/env node
import fs from 'node:fs/promises';
import { existsSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);

function argumentsFor(argv) {
  const options = { positional: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (['--check', '--overwrite', '--allow-low-photos', '--help'].includes(a)) options[a.slice(2)] = true;
    else if (['--browser', '--qa-dir'].includes(a)) {
      if (!argv[i + 1] || argv[i + 1].startsWith('--')) throw new Error(`${a} 缺少参数`);
      options[a.slice(2)] = argv[++i];
    } else if (a.startsWith('--')) throw new Error(`未知参数：${a}`);
    else options.positional.push(a);
  }
  return options;
}

function tryLoadPlaywright() {
  const configured = process.env.TRAVEL_ASSISTANT_PLAYWRIGHT;
  if (configured) return require(path.resolve(configured));
  try { return require('playwright'); } catch {}
  try { return createRequire(path.join(process.cwd(), 'package.json'))('playwright'); } catch {}
  return null;
}

function findInPath(cmd) {
  const pathEnv = process.env.PATH || '';
  const dirs = pathEnv.split(path.delimiter).filter(Boolean);
  const exts = process.platform === 'win32' ? ['.exe', '.cmd', '.bat', ''] : [''];
  for (const dir of dirs) {
    for (const ext of exts) {
      const candidate = path.join(dir, cmd + ext);
      if (existsSync(candidate)) return candidate;
    }
  }
  return null;
}

function findBrowserExecutable(options) {
  const explicit = options.browser || process.env.TRAVEL_ASSISTANT_BROWSER;
  if (explicit) {
    const resolved = path.resolve(explicit);
    if (!existsSync(resolved)) throw new Error(`指定的浏览器文件不存在：${resolved}`);
    return resolved;
  }

  const candidates = [];
  if (process.platform === 'darwin') {
    candidates.push(
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
      '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
      path.join(os.homedir(), 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
      path.join(os.homedir(), 'Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
    );
  } else if (process.platform === 'win32') {
    const bases = [process.env.PROGRAMFILES, process.env['PROGRAMFILES(X86)'], process.env.LOCALAPPDATA].filter(Boolean);
    for (const base of bases) {
      candidates.push(
        path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        path.join(base, 'Chromium', 'Application', 'chrome.exe'),
        path.join(base, 'BraveSoftware', 'Brave-Browser', 'Application', 'brave.exe'),
      );
    }
  } else {
    for (const cmd of ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge', 'microsoft-edge-stable']) {
      const found = findInPath(cmd);
      if (found) candidates.push(found);
    }
  }

  for (const candidate of candidates) {
    if (candidate && existsSync(candidate)) return candidate;
  }
  throw new Error('没有可用的 Chrome/Chromium/Edge。请安装 Google Chrome 或 Microsoft Edge，或使用 --browser 指定浏览器；PDF 尚未生成。');
}

function stripQueryHash(ref) {
  return ref.split('#')[0].split('?')[0].trim();
}

function isRemoteRef(ref) {
  const s = ref.trim();
  return /^(https?:)?\/\//i.test(s);
}

function isNonFileRef(ref) {
  const s = ref.trim();
  return /^(data:|blob:|about:|javascript:|#)/i.test(s);
}

function parseAttr(tag, attrName) {
  const re = new RegExp(`\\b${attrName}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s"'=<>` + '`' + `]+))`, 'i');
  const m = tag.match(re);
  return m ? (m[1] ?? m[2] ?? m[3] ?? '').trim() : null;
}

function extractCssUrls(cssText) {
  const urls = [];
  const cleanCss = cssText.replace(/\/\*[\s\S]*?\*\//g, '');
  const urlRe = /url\(\s*(?:"([^"]*)"|'([^']*)'|([^)"'\s]+))\s*\)/gi;
  let m;
  while ((m = urlRe.exec(cleanCss)) !== null) {
    const u = (m[1] ?? m[2] ?? m[3] ?? '').trim();
    if (u) urls.push(u);
  }
  const importRe = /@import\s+(?:url\(\s*)?(?:"([^"]*)"|'([^']*)')/gi;
  while ((m = importRe.exec(cleanCss)) !== null) {
    const u = (m[1] ?? m[2] ?? '').trim();
    if (u) urls.push(u);
  }
  return urls;
}

async function runStaticChecks(input, html, options = {}) {
  const unfinished = [...new Set(html.match(/\{\{[A-Z][A-Z0-9_]*\}\}/g) || [])];
  if (unfinished.length) throw new Error(`仍有未填写项：${unfinished.join(', ')}`);

  const titleMatch = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  const title = titleMatch ? titleMatch[1].replace(/\s+/g, ' ').trim() : '';

  const bodyMatch = html.match(/<body[^>]*>([\s\S]*?)<\/body>/i);
  const contentSource = bodyMatch ? bodyMatch[1] : html;
  const strippedText = contentSource
    .replace(/<!--[\s\S]*?-->/g, ' ')
    .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, ' ')
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (!strippedText.length) throw new Error('文档正文为空。');

  const baseDir = path.dirname(input);
  const remoteRefs = [];
  const missingImages = [];
  const resourceErrors = [];
  const checkedCssFiles = new Set();
  const uniqueBitmapImages = new Set();
  const uniqueSvgImages = new Set();

  const htmlNoComments = html.replace(/<!--[\s\S]*?-->/g, '');
  const tagRe = /<(img|script|iframe|source|video|audio|embed|object|link)\b[^>]*>/gi;
  let imageCount = 0;
  let m;

  while ((m = tagRe.exec(htmlNoComments)) !== null) {
    const tag = m[0];
    const name = m[1].toLowerCase();
    if (name === 'img') {
      imageCount++;
      const src = parseAttr(tag, 'src');
      if (!src) {
        missingImages.push('(empty src)');
        continue;
      }
      if (isRemoteRef(src)) {
        remoteRefs.push(src);
      } else if (!isNonFileRef(src)) {
        const clean = decodeURIComponent(stripQueryHash(src));
        const resolved = path.resolve(baseDir, clean);
        if (!existsSync(resolved)) {
          missingImages.push(src);
        } else if (/\.svg$/i.test(clean)) {
          uniqueSvgImages.add(resolved);
        } else if (/\.(jpe?g|png|webp|avif|gif)$/i.test(clean)) {
          uniqueBitmapImages.add(resolved);
        }
      } else if (/^data:image\/(jpe?g|png|webp|avif|gif)/i.test(src)) {
        uniqueBitmapImages.add(src.slice(0, 64));
      } else if (/^data:image\/svg\+xml/i.test(src)) {
        uniqueSvgImages.add(src.slice(0, 64));
      }
    } else if (name === 'link') {
      const rel = (parseAttr(tag, 'rel') || '').toLowerCase();
      const href = parseAttr(tag, 'href');
      if (!href) continue;
      const nonEmbeddedRel = /\b(canonical|alternate|author|help|license|next|prev|external|noopener)\b/.test(rel);
      if (!nonEmbeddedRel) {
        if (isRemoteRef(href)) {
          remoteRefs.push(href);
        } else if (!isNonFileRef(href)) {
          const clean = decodeURIComponent(stripQueryHash(href));
          const resolved = path.resolve(baseDir, clean);
          if (!existsSync(resolved)) {
            resourceErrors.push(href);
          } else if (/\bstylesheet\b/.test(rel) && !checkedCssFiles.has(resolved)) {
            checkedCssFiles.add(resolved);
            const cssText = await fs.readFile(resolved, 'utf8');
            for (const cssUrl of extractCssUrls(cssText)) {
              if (isRemoteRef(cssUrl)) remoteRefs.push(cssUrl);
            }
          }
        }
      }
    } else if (name === 'object') {
      const dataAttr = parseAttr(tag, 'data');
      if (dataAttr && isRemoteRef(dataAttr)) remoteRefs.push(dataAttr);
    } else {
      const src = parseAttr(tag, 'src');
      if (src && isRemoteRef(src)) remoteRefs.push(src);
      if (name === 'video') {
        const poster = parseAttr(tag, 'poster');
        if (poster && isRemoteRef(poster)) remoteRefs.push(poster);
      }
    }
  }

  const styleBlockRe = /<style\b[^>]*>([\s\S]*?)<\/style>/gi;
  while ((m = styleBlockRe.exec(htmlNoComments)) !== null) {
    for (const cssUrl of extractCssUrls(m[1])) {
      if (isRemoteRef(cssUrl)) remoteRefs.push(cssUrl);
    }
  }

  if (remoteRefs.length) {
    throw new Error(`文档含远程资源，导出仅允许本地文件：${[...new Set(remoteRefs)].join(', ')}`);
  }
  if (resourceErrors.length || missingImages.length) {
    throw new Error(`有资源加载失败：${JSON.stringify({ resourceErrors, missingImages })}`);
  }
  if (strippedText.length > 3200 && uniqueBitmapImages.size < 5 && !options['allow-low-photos']) {
    throw new Error(
      `图文密度不足：正文 ${strippedText.length} 字但仅检出 ${uniqueBitmapImages.size} 张独立实景位图（要求 >= 5 张）。请调用 travel_kit.py fetch-photo 补充地标/美食/风物实景图；仅测试或特殊无图场景可加 --allow-low-photos。`
    );
  }

  return {
    title,
    textLength: strippedText.length,
    images: imageCount,
    uniqueBitmapImages: uniqueBitmapImages.size,
    uniqueSvgImages: uniqueSvgImages.size,
    missingImages: [],
    overflow: [],
    staticVerified: true,
  };
}

async function launchPlaywright(chromium, options) {
  const explicit = options.browser || process.env.TRAVEL_ASSISTANT_BROWSER;
  if (explicit) return chromium.launch({ headless: true, executablePath: path.resolve(explicit) });
  if (existsSync(chromium.executablePath())) return chromium.launch({ headless: true });
  try { return await chromium.launch({ headless: true, channel: 'chrome' }); }
  catch {
    const fallback = findBrowserExecutable(options);
    return chromium.launch({ headless: true, executablePath: fallback });
  }
}

async function runWithPlaywright(pw, options, input, output) {
  const browser = await launchPlaywright(pw.chromium, options);
  try {
    if (options.check) {
      console.log(JSON.stringify({ ready: true, engine: 'playwright', browser: browser.version() }));
      return;
    }
    const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 794, height: 1123 } });
    const blocked = [];
    await context.route('**/*', async route => {
      const url = route.request().url();
      if (/^(file:|data:|about:|blob:)/i.test(url)) await route.continue();
      else { blocked.push(url); await route.abort(); }
    });
    const page = await context.newPage();
    const resourceErrors = [];
    page.on('requestfailed', request => resourceErrors.push(request.url()));
    await page.goto(pathToFileURL(input).href, { waitUntil: 'networkidle', timeout: 30000 });
    await page.emulateMedia({ media: 'print' });
    await page.evaluate(() => document.fonts.ready);
    const checks = await page.evaluate(() => {
      const body = document.body;
      const right = body.getBoundingClientRect().right;
      const overflow = [...body.querySelectorAll('*')].filter(el => {
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && (rect.right > right + 2 || el.scrollWidth > el.clientWidth + 3);
      }).slice(0, 12).map(el => ({ tag: el.tagName, text: (el.textContent || '').trim().slice(0, 70) }));
      return {
        title: document.title,
        textLength: body.innerText.trim().length,
        images: document.images.length,
        missingImages: [...document.images].filter(im => !im.complete || im.naturalWidth === 0).map(im => im.getAttribute('src')),
        overflow,
      };
    });
    if (!checks.textLength) throw new Error('文档正文为空。');
    if (blocked.length) throw new Error(`文档含远程资源，导出仅允许本地文件：${blocked.join(', ')}`);
    if (resourceErrors.length || checks.missingImages.length) throw new Error(`有资源加载失败：${JSON.stringify({ resourceErrors, missingImages: checks.missingImages })}`);
    if (checks.overflow.length) throw new Error(`发现横向内容溢出：${JSON.stringify(checks.overflow)}`);
    await fs.mkdir(path.dirname(output), { recursive: true });
    const pdf = await page.pdf({
      format: 'A4', printBackground: true, preferCSSPageSize: true,
      displayHeaderFooter: true, headerTemplate: '<span></span>',
      footerTemplate: '<div style="font-size:8px;color:#69766c;width:100%;text-align:center;font-family:Arial,sans-serif">TRAVEL ASSISTANT &nbsp; · &nbsp; <span class="pageNumber"></span> / <span class="totalPages"></span></div>',
      margin: { top: '15mm', right: '15mm', bottom: '18mm', left: '15mm' },
    });
    if (pdf.length < 1000 || pdf.subarray(0, 5).toString() !== '%PDF-') throw new Error('浏览器未返回有效 PDF。');
    await fs.writeFile(output, pdf, { flag: options.overwrite ? 'w' : 'wx' });
    if (options['qa-dir']) {
      const qa = path.resolve(options['qa-dir']);
      await fs.mkdir(qa, { recursive: true });
      await page.screenshot({ path: path.join(qa, 'html-preview.png'), fullPage: true });
      await fs.writeFile(path.join(qa, 'render-check.json'), JSON.stringify({ engine: 'playwright', ...checks }, null, 2));
    }
    console.log(JSON.stringify({
      generated: true, engine: 'playwright', pdf: output, bytes: pdf.length, checks,
      next: '仍需渲染 PDF 全页进行视觉检查；HTML 截图不是 PDF 分页验收。'
    }, null, 2));
  } finally { await browser.close(); }
}

async function runWithChromeCli(options, input, output, staticChecks) {
  const browserPath = findBrowserExecutable(options);
  if (options.check) {
    const versionOut = execFileSync(browserPath, ['--version'], { encoding: 'utf8', timeout: 10000 }).trim();
    console.log(JSON.stringify({
      ready: true,
      engine: 'chrome-cli',
      browser: versionOut,
      executable: browserPath,
      note: '使用本机浏览器直出模式（无需安装 Playwright）',
    }));
    return;
  }

  const tmpRoot = await fs.mkdtemp(path.join(os.tmpdir(), 'travel-pdf-'));
  const userDataDir = path.join(tmpRoot, 'profile');
  const tmpPdf = path.join(tmpRoot, 'output.pdf');
  const fileUrl = pathToFileURL(input).href;

  try {
    await fs.mkdir(userDataDir, { recursive: true });
    const baseFlags = [
      '--headless=new',
      '--disable-gpu',
      '--no-first-run',
      '--no-default-browser-check',
      '--disable-extensions',
      '--disable-background-networking',
      `--user-data-dir=${userDataDir}`,
    ];

    execFileSync(browserPath, [
      ...baseFlags,
      '--no-pdf-header-footer',
      `--print-to-pdf=${tmpPdf}`,
      fileUrl,
    ], { stdio: ['ignore', 'pipe', 'pipe'], timeout: 60000 });

    if (!existsSync(tmpPdf)) throw new Error('本机浏览器未能输出临时 PDF 文件。');
    const pdf = await fs.readFile(tmpPdf);
    if (pdf.length < 1000 || pdf.subarray(0, 5).toString() !== '%PDF-') {
      throw new Error('浏览器未返回有效 PDF。');
    }

    await fs.mkdir(path.dirname(output), { recursive: true });
    await fs.writeFile(output, pdf, { flag: options.overwrite ? 'w' : 'wx' });

    const checks = { engine: 'chrome-cli', executable: browserPath, ...staticChecks };
    if (options['qa-dir']) {
      const qa = path.resolve(options['qa-dir']);
      await fs.mkdir(qa, { recursive: true });
      const previewPath = path.join(qa, 'html-preview.png');
      try {
        execFileSync(browserPath, [
          ...baseFlags,
          `--screenshot=${previewPath}`,
          '--window-size=794,1400',
          '--hide-scrollbars',
          fileUrl,
        ], { stdio: ['ignore', 'pipe', 'pipe'], timeout: 30000 });
      } catch (shotErr) {
        checks.qaScreenshotWarning = shotErr.message;
      }
      await fs.writeFile(path.join(qa, 'render-check.json'), JSON.stringify(checks, null, 2));
    }

    console.log(JSON.stringify({
      generated: true,
      engine: 'chrome-cli',
      pdf: output,
      bytes: pdf.length,
      checks,
      next: '已使用本机浏览器零依赖导出。仍需将 PDF 全页渲染或打开逐页核对排版与分页。',
    }, null, 2));
  } finally {
    await fs.rm(tmpRoot, { recursive: true, force: true });
  }
}

async function main() {
  const options = argumentsFor(process.argv.slice(2));
  if (options.help) {
    console.log('用法：node render_pdf.mjs input.html output.pdf [--browser FILE] [--qa-dir DIR] [--overwrite] [--allow-low-photos]\n环境检查：node render_pdf.mjs --check');
    return;
  }
  if (!options.check && options.positional.length !== 2) {
    throw new Error('需要输入 HTML 与输出 PDF 路径，参见 --help。');
  }

  let input, output, staticChecks;
  if (!options.check) {
    [input, output] = options.positional.map(p => path.resolve(p));
    if (!/\.html?$/i.test(input) || !/\.pdf$/i.test(output)) {
      throw new Error('输入必须为 .html/.htm，输出必须为 .pdf。');
    }
    if (!existsSync(input)) throw new Error(`输入 HTML 不存在：${input}`);
    if (existsSync(output) && !options.overwrite) {
      throw new Error('输出已存在；请使用新名称，或仅对自己的生成稿使用 --overwrite。');
    }
    const html = await fs.readFile(input, 'utf8');
    staticChecks = await runStaticChecks(input, html, options);
  }

  const pw = tryLoadPlaywright();
  if (pw) {
    await runWithPlaywright(pw, options, input, output);
  } else {
    await runWithChromeCli(options, input, output, staticChecks);
  }
}

main().catch(error => {
  console.error(JSON.stringify({ error: error.message, completed: false }));
  process.exitCode = 1;
});

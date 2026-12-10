/**
 * Headless Chrome Visual QA Audit for Cozy Home Dispatch (cozyhomedispatch.com).
 *
 * Captures screenshots (Desktop 1440x900, Desktop Scroll, Mobile 390x844,
 * latest 2 articles, and flagged articles) and outputs a structured JSON DOM report.
 *
 * Usage:
 *   node scripts/headless_visual_audit.mjs [--local] [--base-url https://cozyhomedispatch.com]
 *     [--out-dir tmp/visual_audit] [--flagged /articles/a.html,/articles/b.html]
 *     [--max-flagged 5] [--strict]
 */

import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..");

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".xml": "application/xml; charset=utf-8",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8",
};

function parseArgs(argv) {
  const args = {
    baseUrl: process.env.AUDIT_BASE_URL || "https://cozyhomedispatch.com",
    local: false,
    outDir: path.join(REPO_ROOT, "tmp", "visual_audit"),
    flagged: [],
    maxFlagged: 5,
    strict: false,
  };

  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (token === "--local") {
      args.local = true;
    } else if (token === "--strict") {
      args.strict = true;
    } else if (token === "--base-url" && argv[i + 1]) {
      args.baseUrl = argv[++i].replace(/\/+$/, "");
    } else if (token === "--out-dir" && argv[i + 1]) {
      args.outDir = path.resolve(REPO_ROOT, argv[++i]);
    } else if (token === "--flagged" && argv[i + 1]) {
      args.flagged = argv[++i]
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    } else if (token === "--max-flagged" && argv[i + 1]) {
      const n = Number.parseInt(argv[++i], 10);
      if (Number.isFinite(n) && n >= 0) args.maxFlagged = n;
    }
  }
  return args;
}

function findChromeExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.PUPPETEER_EXECUTABLE_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium-browser",
    "/usr/bin/chromium",
  ].filter(Boolean);

  for (const exe of candidates) {
    if (fs.existsSync(exe)) return exe;
  }
  throw new Error(
    "No Chrome/Edge executable found. Set CHROME_PATH or install Chrome/Chromium."
  );
}

function startLocalStaticServer(rootDir) {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      try {
        const reqUrl = new URL(req.url || "/", "http://127.0.0.1");
        let relPath = decodeURIComponent(reqUrl.pathname);
        if (relPath === "/") relPath = "/index.html";
        const safeRel = path.normalize(relPath).replace(/^(\.\.[/\\])+/, "");
        let filePath = path.join(rootDir, safeRel);

        if (!filePath.startsWith(rootDir)) {
          res.writeHead(403);
          res.end("Forbidden");
          return;
        }
        if (fs.existsSync(filePath) && fs.statSync(filePath).isDirectory()) {
          filePath = path.join(filePath, "index.html");
        }
        if (!fs.existsSync(filePath)) {
          res.writeHead(404);
          res.end("Not found");
          return;
        }
        const ext = path.extname(filePath).toLowerCase();
        res.writeHead(200, {
          "Content-Type": MIME_TYPES[ext] || "application/octet-stream",
          "Cache-Control": "no-store",
        });
        fs.createReadStream(filePath).pipe(res);
      } catch (err) {
        res.writeHead(500);
        res.end(String(err));
      }
    });
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      resolve({
        server,
        baseUrl: `http://127.0.0.1:${addr.port}`,
      });
    });
  });
}

function loadArticlesCatalog() {
  const articlesPath = path.join(REPO_ROOT, "data", "articles.json");
  if (!fs.existsSync(articlesPath)) return [];
  try {
    const raw = JSON.parse(fs.readFileSync(articlesPath, "utf-8"));
    return Array.isArray(raw) ? raw : [];
  } catch {
    return [];
  }
}

function normalizePath(p) {
  if (!p) return "";
  if (p.startsWith("http://") || p.startsWith("https://")) {
    try {
      return new URL(p).pathname;
    } catch {
      return p;
    }
  }
  return p.startsWith("/") ? p : `/${p}`;
}

function slugFromPath(relPath) {
  return relPath
    .replace(/^\/+/, "")
    .replace(/\.html$/i, "")
    .replace(/[^a-zA-Z0-9_-]+/g, "-")
    .slice(0, 64);
}

function detectFlaggedArticles(articles) {
  const flagged = [];
  for (const art of articles) {
    if (art?.status !== "published") continue;
    const relUrl = art.rel_url || (art.slug && art.hash6 ? `/articles/${art.slug}-${art.hash6}.html` : "");
    if (!relUrl) continue;

    const reasons = [];
    if (art.flagged === true || art.visual_flagged === true) {
      reasons.push("explicit_flag");
    }
    const credit = String(art.media_credit_html || "").toLowerCase();
    if (credit.includes("editorial graphic") || credit.includes("editorial illustration")) {
      reasons.push("fallback_credit");
    }
    const imgLocal = String(art.image_local || "").replace(/^\/+/, "");
    if (!imgLocal) {
      reasons.push("missing_image_local");
    } else {
      const diskPath = path.join(REPO_ROOT, imgLocal);
      if (!fs.existsSync(diskPath)) {
        reasons.push("missing_image_file");
      } else if (fs.statSync(diskPath).size < 15 * 1024) {
        reasons.push("small_fallback_image");
      }
    }

    if (reasons.length > 0) {
      flagged.push({ path: relUrl, reasons });
    }
  }
  return flagged;
}

async function triggerLazyLoadAndSettle(page) {
  await page.evaluate(async () => {
    const imgs = Array.from(document.images);
    for (const img of imgs) {
      if (img.loading === "lazy") {
        img.loading = "eager";
      }
    }
    const step = 600;
    const maxY = Math.min(document.body.scrollHeight, 6000);
    for (let y = 0; y <= maxY; y += step) {
      window.scrollTo(0, y);
      await new Promise((r) => setTimeout(r, 120));
    }
    window.scrollTo(0, 0);
  });

  await page.evaluate(async () => {
    await Promise.all(
      Array.from(document.images).map((img) => {
        if (img.complete) return Promise.resolve();
        return new Promise((resolve) => {
          const timer = setTimeout(resolve, 4000);
          img.addEventListener("load", () => { clearTimeout(timer); resolve(); }, { once: true });
          img.addEventListener("error", () => { clearTimeout(timer); resolve(); }, { once: true });
        });
      })
    );
  });
}

async function inspectDom(page, viewportName, isMobile, baseOrigin, imageByteSizes) {
  return await page.evaluate(
    ({ viewportName, isMobile, baseOrigin, imageByteSizes }) => {
      const imgs = Array.from(document.images);
      const broken_images = [];
      const fallback_images = [];
      const srcCounts = new Map();

      for (const img of imgs) {
        const rawSrc = img.getAttribute("src") || "";
        const resolvedSrc = img.currentSrc || img.src || rawSrc;
        let pathname = resolvedSrc;
        try {
          pathname = new URL(resolvedSrc, baseOrigin).pathname;
        } catch {
          pathname = rawSrc;
        }

        const isVisible = img.getClientRects().length > 0 && window.getComputedStyle(img).display !== "none";
        if (isVisible && (!img.complete || img.naturalWidth === 0)) {
          broken_images.push({
            src: rawSrc,
            resolved_src: resolvedSrc,
            alt: img.alt || "",
          });
        }

        const inPromoWidget = Boolean(
          img.closest(".wirecutter-card, .promo-inline-mobile, .promo-sticky-mobile, .promo-sticky-pc")
        );
        if (!inPromoWidget) {
          srcCounts.set(pathname, (srcCounts.get(pathname) || 0) + 1);
        }

        const fig = img.closest("figure");
        const captionText = fig?.querySelector(".media-credit, figcaption")?.textContent?.toLowerCase() || "";
        const byteSize = imageByteSizes[pathname] ?? null;
        const isFallbackCredit =
          captionText.includes("editorial graphic") ||
          captionText.includes("editorial illustration");
        const isFallbackPath = /default\.jpg|fallback/i.test(pathname);
        const isTinyFallback = typeof byteSize === "number" && byteSize > 0 && byteSize < 15360;

        if (isFallbackCredit || isFallbackPath || isTinyFallback) {
          fallback_images.push({
            src: pathname,
            alt: img.alt || "",
            reason: isFallbackCredit
              ? "fallback_credit"
              : isFallbackPath
                ? "fallback_filename"
                : `small_image_${byteSize}B`,
          });
        }
      }

      const duplicate_images = [];
      for (const [src, count] of srcCounts.entries()) {
        if (count > 1) {
          duplicate_images.push({ src, count });
        }
      }

      const docEl = document.documentElement;
      const scrollWidth = docEl.scrollWidth;
      const clientWidth = docEl.clientWidth;
      const overflow = scrollWidth > clientWidth;

      let offending_elements = [];
      if (isMobile && overflow) {
        const elems = Array.from(document.querySelectorAll("body *"));
        for (const el of elems) {
          const rect = el.getBoundingClientRect();
          if (rect.width > 0 && rect.right > clientWidth + 1) {
            offending_elements.push({
              tag: el.tagName.toLowerCase(),
              className: typeof el.className === "string" ? el.className : "",
              right: Math.round(rect.right),
              clientWidth,
            });
            if (offending_elements.length >= 10) break;
          }
        }
      }

      return {
        viewport: viewportName,
        title: document.title,
        total_images: imgs.length,
        image_paths: Array.from(srcCounts.keys()),
        broken_images,
        duplicate_images,
        fallback_images,
        horizontal_overflow: {
          overflow,
          scrollWidth,
          clientWidth,
          offending_elements,
        },
      };
    },
    { viewportName, isMobile, baseOrigin, imageByteSizes }
  );
}

async function auditTarget({
  browser,
  baseUrl,
  targetPath,
  label,
  screenshotPrefix,
  outDir,
  captureScroll = false,
  flagReasons = [],
}) {
  const url = `${baseUrl}${targetPath}`;
  const pageResult = {
    label,
    path: targetPath,
    url,
    flag_reasons: flagReasons,
    http_status: null,
    console_errors: [],
    page_errors: [],
    failed_requests: [],
    viewports: {},
    screenshots: [],
  };

  const page = await browser.newPage();
  const imageByteSizes = {};

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      pageResult.console_errors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => {
    pageResult.page_errors.push(String(err));
  });
  page.on("requestfailed", (req) => {
    const reqUrl = req.url();
    if (reqUrl.startsWith(baseUrl) || req.resourceType() === "image") {
      pageResult.failed_requests.push({
        url: reqUrl,
        type: req.resourceType(),
        reason: req.failure()?.errorText || "requestfailed",
      });
    }
  });
  page.on("response", (res) => {
    try {
      const resUrl = res.url();
      const status = res.status();
      const req = res.request();
      if (status >= 400 && (resUrl.startsWith(baseUrl) || req.resourceType() === "image")) {
        pageResult.failed_requests.push({
          url: resUrl,
          type: req.resourceType(),
          status,
        });
      }
      if (req.resourceType() === "image" && status === 200) {
        const lenHeader = res.headers()["content-length"];
        if (lenHeader) {
          const p = new URL(resUrl).pathname;
          imageByteSizes[p] = Number.parseInt(lenHeader, 10);
        }
      }
    } catch {
      // Ignore response parsing errors
    }
  });

  try {
    // 1. Desktop 1440x900
    await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
    const resp = await page.goto(url, { waitUntil: "networkidle2", timeout: 30000 });
    pageResult.http_status = resp ? resp.status() : null;

    await triggerLazyLoadAndSettle(page);

    const desktopShot = path.join(outDir, `${screenshotPrefix}-desktop.png`);
    await page.screenshot({ path: desktopShot, fullPage: false });
    pageResult.screenshots.push(path.relative(REPO_ROOT, desktopShot).replace(/\\/g, "/"));

    const desktopDom = await inspectDom(page, "desktop", false, baseUrl, imageByteSizes);
    pageResult.viewports.desktop = desktopDom;

    // 2. Desktop Scroll (Homepage or when requested)
    if (captureScroll) {
      await page.evaluate(() => window.scrollTo(0, 900));
      await new Promise((r) => setTimeout(r, 300));
      const scrollShot = path.join(outDir, `${screenshotPrefix}-desktop-scroll.png`);
      await page.screenshot({ path: scrollShot, fullPage: false });
      pageResult.screenshots.push(path.relative(REPO_ROOT, scrollShot).replace(/\\/g, "/"));
      await page.evaluate(() => window.scrollTo(0, 0));
    }

    // 3. Mobile 390x844
    await page.setViewport({
      width: 390,
      height: 844,
      deviceScaleFactor: 2,
      isMobile: true,
      hasTouch: true,
    });
    await triggerLazyLoadAndSettle(page);
    await new Promise((r) => setTimeout(r, 250));

    const mobileShot = path.join(outDir, `${screenshotPrefix}-mobile.png`);
    await page.screenshot({ path: mobileShot, fullPage: false });
    pageResult.screenshots.push(path.relative(REPO_ROOT, mobileShot).replace(/\\/g, "/"));

    const mobileDom = await inspectDom(page, "mobile", true, baseUrl, imageByteSizes);
    pageResult.viewports.mobile = mobileDom;
  } catch (err) {
    pageResult.page_errors.push(`Audit navigation error: ${String(err)}`);
  } finally {
    await page.close();
  }

  return pageResult;
}

async function discoverLatestFromHome(browser, baseUrl) {
  const page = await browser.newPage();
  try {
    await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded", timeout: 25000 });
    const links = await page.evaluate(() => {
      const anchors = Array.from(document.querySelectorAll('a[href*="/articles/"]'));
      const seen = new Set();
      const out = [];
      for (const a of anchors) {
        try {
          const u = new URL(a.getAttribute("href"), location.origin);
          if (!seen.has(u.pathname)) {
            seen.add(u.pathname);
            out.push(u.pathname);
          }
        } catch {
          // Ignore malformed URL
        }
      }
      return out.slice(0, 2);
    });
    return links;
  } catch {
    return [];
  } finally {
    await page.close();
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  fs.mkdirSync(args.outDir, { recursive: true });

  let localServer = null;
  let baseUrl = args.baseUrl;
  if (args.local) {
    localServer = await startLocalStaticServer(REPO_ROOT);
    baseUrl = localServer.baseUrl;
  }

  const chromePath = findChromeExecutable();
  const browser = await puppeteer.launch({
    executablePath: chromePath,
    headless: "new",
    args: [
      "--no-sandbox",
      "--disable-setuid-sandbox",
      "--disable-dev-shm-usage",
      "--disable-gpu",
    ],
  });

  try {
    const articles = loadArticlesCatalog();
    const published = articles
      .filter((a) => a?.status === "published")
      .sort((a, b) => String(b.published_at || "").localeCompare(String(a.published_at || "")));

    let latestPaths = published
      .slice(0, 2)
      .map((a) => a.rel_url || (a.slug && a.hash6 ? `/articles/${a.slug}-${a.hash6}.html` : ""))
      .filter(Boolean);

    if (latestPaths.length === 0) {
      latestPaths = await discoverLatestFromHome(browser, baseUrl);
    }

    const latestSet = new Set(latestPaths.map(normalizePath));
    const autoFlagged = detectFlaggedArticles(articles);
    const flaggedMap = new Map();

    for (const p of args.flagged) {
      const norm = normalizePath(p);
      if (norm && !latestSet.has(norm)) {
        flaggedMap.set(norm, ["cli_flagged"]);
      }
    }
    for (const f of autoFlagged) {
      const norm = normalizePath(f.path);
      if (norm && !latestSet.has(norm)) {
        const existing = flaggedMap.get(norm) || [];
        flaggedMap.set(norm, Array.from(new Set([...existing, ...f.reasons])));
      }
    }

    const flaggedEntries = Array.from(flaggedMap.entries()).slice(0, args.maxFlagged);

    const pages = [];

    // 1. Homepage (Desktop 1440x900, Desktop Scroll, Mobile 390x844)
    pages.push(
      await auditTarget({
        browser,
        baseUrl,
        targetPath: "/",
        label: "homepage",
        screenshotPrefix: "home",
        outDir: args.outDir,
        captureScroll: true,
      })
    );

    // 2. Latest 2 articles
    for (let i = 0; i < latestPaths.length; i++) {
      const artPath = normalizePath(latestPaths[i]);
      pages.push(
        await auditTarget({
          browser,
          baseUrl,
          targetPath: artPath,
          label: `latest_${i + 1}`,
          screenshotPrefix: `latest-${i + 1}`,
          outDir: args.outDir,
          captureScroll: false,
        })
      );
    }

    // 3. Flagged articles
    for (let i = 0; i < flaggedEntries.length; i++) {
      const [flaggedPath, reasons] = flaggedEntries[i];
      pages.push(
        await auditTarget({
          browser,
          baseUrl,
          targetPath: flaggedPath,
          label: `flagged_${i + 1}`,
          screenshotPrefix: `flagged-${i + 1}-${slugFromPath(flaggedPath)}`,
          outDir: args.outDir,
          captureScroll: false,
          flagReasons: reasons,
        })
      );
    }

    // Cross-page duplicate image check across article pages (hero images)
    const heroByImage = new Map();
    for (const p of pages) {
      if (p.label === "homepage") continue;
      const heroPath = (p.viewports.desktop?.image_paths || [])[0];
      if (heroPath) {
        const list = heroByImage.get(heroPath) || [];
        list.push(p.path);
        heroByImage.set(heroPath, list);
      }
    }
    const cross_page_duplicate_images = [];
    for (const [imgPath, pagePaths] of heroByImage.entries()) {
      if (pagePaths.length > 1) {
        cross_page_duplicate_images.push({ image: imgPath, pages: pagePaths });
      }
    }

    let brokenImagesCount = 0;
    let samePageDuplicateCount = 0;
    let fallbackImagesCount = 0;
    let consoleErrorCount = 0;
    let mobileOverflowPages = 0;

    for (const p of pages) {
      const deskBroken = p.viewports.desktop?.broken_images?.length || 0;
      const mobBroken = p.viewports.mobile?.broken_images?.length || 0;
      brokenImagesCount += Math.max(deskBroken, mobBroken);

      const deskDup = p.viewports.desktop?.duplicate_images?.length || 0;
      samePageDuplicateCount += deskDup;

      const deskFallback = p.viewports.desktop?.fallback_images?.length || 0;
      fallbackImagesCount += deskFallback;

      consoleErrorCount +=
        p.console_errors.length + p.page_errors.length + p.failed_requests.length;

      if (p.viewports.mobile?.horizontal_overflow?.overflow) {
        mobileOverflowPages += 1;
      }
    }

    const hasCriticalFailure =
      brokenImagesCount > 0 || consoleErrorCount > 0 || mobileOverflowPages > 0;
    const hasWarnings =
      fallbackImagesCount > 0 ||
      samePageDuplicateCount > 0 ||
      cross_page_duplicate_images.length > 0;

    const status = hasCriticalFailure ? "fail" : hasWarnings ? "warn" : "pass";

    const report = {
      checked_at: new Date().toISOString(),
      mode: args.local ? "local" : "live",
      base_url: args.local ? "local-static-server" : baseUrl,
      status,
      totals: {
        pages_audited: pages.length,
        broken_images: brokenImagesCount,
        same_page_duplicate_images: samePageDuplicateCount,
        cross_page_duplicate_images: cross_page_duplicate_images.length,
        fallback_images: fallbackImagesCount,
        console_and_network_errors: consoleErrorCount,
        mobile_overflow_pages: mobileOverflowPages,
      },
      cross_page_duplicate_images,
      screenshots: pages.flatMap((p) => p.screenshots),
      pages,
    };

    const reportPath = path.join(args.outDir, "report.json");
    fs.writeFileSync(reportPath, JSON.stringify(report, null, 2), "utf-8");

    console.log(
      `[headless_visual_audit] status=${status} pages=${pages.length} broken=${brokenImagesCount} ` +
        `fallback=${fallbackImagesCount} console_err=${consoleErrorCount} mobile_overflow=${mobileOverflowPages}`
    );
    console.log(`[headless_visual_audit] Report written: ${reportPath}`);

    if (args.strict && hasCriticalFailure) {
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
    if (localServer) {
      await new Promise((resolve) => localServer.server.close(resolve));
    }
  }
}

main().catch((err) => {
  console.error("[headless_visual_audit] Fatal error:", err);
  process.exit(1);
});

// CDP-attach Reddit comment helper (driven by autopilot/adapters/cdp_adapter.py).
//
// This connects over the Chrome DevTools Protocol to the operator's ALREADY
// RUNNING, logged-in browser and drives their real Reddit session. That is the
// reliable, ban-resistant way to post: a fresh automation browser trips Reddit's
// bot challenge, but the operator's real session sails through. The operator
// launches their Chromium-based browser with --remote-debugging-port=9222 and
// logs into Reddit normally; this script attaches, finds the reply box, fills
// the comment, screenshots, and (only with --submit) clicks the submit button.
//
// Requires: npm install playwright-core
//   (no browser download needed: it connects to the operator's running browser).
//
// Input: a JSON job on stdin OR argv flags. Flags win when present.
//   --cdp-url <url>        default http://localhost:9222
//   --thread <url>         the Reddit thread permalink
//   --comment-file <path>  read the comment text from a file (avoids arg escaping)
//   --screenshot <path>    where to write the screenshot
//   --submit               actually click submit (default: stage only)
// stdin JSON form: {cdpUrl, threadUrl, comment, submit, screenshot}
//
// Output: ALWAYS a single JSON line on stdout, exit 0 even on failure (errors go
// in the JSON, not the exit code), so the Python side can parse reliably:
//   {"ok":bool,"outcome":"staged"|"posted"|"error","url":str|null,
//    "box_selector":str|null,"screenshot":path,"error":str|null}

import { readFileSync } from 'node:fs';
import { chromium } from 'playwright-core';

const REPLY_SELECTORS = [
  'textarea[name="body"]',
  'shreddit-composer textarea',
  'shreddit-composer [contenteditable="true"]',
  'faceplate-textarea-input textarea',
  'div[contenteditable="true"][role="textbox"]',
  '[contenteditable="true"]',
  'textarea',
];

const TRIGGER_RE = /add a comment|join the conversation|what are your thoughts/i;
const SUBMIT_NAME_RE = /^(comment|reply|post|save)$/i;

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--submit') out.submit = true;
    else if (a === '--cdp-url') out.cdpUrl = argv[++i];
    else if (a === '--thread') out.threadUrl = argv[++i];
    else if (a === '--comment-file') out.commentFile = argv[++i];
    else if (a === '--screenshot') out.screenshot = argv[++i];
  }
  return out;
}

function readStdin() {
  try {
    const raw = readFileSync(0, 'utf8');
    if (!raw || !raw.trim()) return {};
    return JSON.parse(raw);
  } catch (_e) {
    return {};
  }
}

function buildJob() {
  const flags = parseArgs(process.argv.slice(2));
  const stdin = (flags.threadUrl || flags.commentFile) ? {} : readStdin();
  let comment = stdin.comment || '';
  if (flags.commentFile) {
    comment = readFileSync(flags.commentFile, 'utf8');
  }
  return {
    cdpUrl: flags.cdpUrl || stdin.cdpUrl || 'http://localhost:9222',
    threadUrl: flags.threadUrl || stdin.threadUrl || '',
    comment,
    submit: flags.submit || Boolean(stdin.submit) || false,
    screenshot: flags.screenshot || stdin.screenshot || '/tmp/cdp-post.png',
  };
}

function threadId(url) {
  const m = /\/comments\/([a-z0-9]+)/i.exec(url || '');
  return m ? m[1] : null;
}

async function findThreadPage(ctx, url) {
  const id = threadId(url);
  if (id) {
    for (const p of ctx.pages()) {
      if ((p.url() || '').includes(id)) return p;
    }
  }
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded' });
  return page;
}

async function firstVisible(page, selectors) {
  for (const sel of selectors) {
    const loc = page.locator(sel).first();
    try {
      if (await loc.isVisible()) return { loc, sel };
    } catch (_e) {
      // selector may be invalid for this page; skip it
    }
  }
  return null;
}

async function openReplyBox(page) {
  let hit = await firstVisible(page, REPLY_SELECTORS);
  if (hit) return hit;
  // No visible box yet: click a trigger that reveals the composer, then retry.
  try {
    const trigger = page.getByText(TRIGGER_RE).first();
    if (await trigger.isVisible()) {
      await trigger.click();
      await page.waitForTimeout(800);
    }
  } catch (_e) {
    // no trigger found; fall through to the retry
  }
  hit = await firstVisible(page, REPLY_SELECTORS);
  return hit;
}

async function fillComment(page, loc, comment) {
  await loc.scrollIntoViewIfNeeded();
  await loc.click();
  try {
    await loc.fill(comment);
  } catch (_e) {
    await page.keyboard.type(comment);
  }
}

async function clickSubmit(page) {
  try {
    const byRole = page.getByRole('button', { name: SUBMIT_NAME_RE }).first();
    if (await byRole.isVisible()) {
      await byRole.click();
      return true;
    }
  } catch (_e) {
    // fall through to the next strategy
  }
  try {
    const byType = page.locator('button[type="submit"]').first();
    if (await byType.isVisible()) {
      await byType.click();
      return true;
    }
  } catch (_e) {
    // fall through to the next strategy
  }
  try {
    const byText = page.getByText(/^comment$/i).first();
    if (await byText.isVisible()) {
      await byText.click();
      return true;
    }
  } catch (_e) {
    // give up: report not-submitted
  }
  return false;
}

async function main() {
  const job = buildJob();
  const result = {
    ok: false,
    outcome: 'error',
    url: null,
    box_selector: null,
    screenshot: job.screenshot,
    error: null,
  };

  let browser = null;
  try {
    browser = await chromium.connectOverCDP(job.cdpUrl);
    const contexts = browser.contexts();
    if (!contexts.length) throw new Error('no browser context over CDP');
    const ctx = contexts[0];

    const page = await findThreadPage(ctx, job.threadUrl);
    await page.bringToFront();

    const hit = await openReplyBox(page);
    if (!hit) {
      try { await page.screenshot({ path: job.screenshot }); } catch (_e) { /* best effort */ }
      result.error = 'reply box not found';
      console.log(JSON.stringify(result));
      return;
    }

    result.box_selector = hit.sel;
    await fillComment(page, hit.loc, job.comment);

    try { await page.screenshot({ path: job.screenshot }); } catch (_e) { /* best effort */ }

    if (job.submit) {
      const clicked = await clickSubmit(page);
      if (!clicked) {
        result.error = 'submit button not found';
        console.log(JSON.stringify(result));
        return;
      }
      await page.waitForTimeout(2500);
      let url = page.url();
      try {
        const id = threadId(job.threadUrl);
        const link = page
          .locator('a[href*="/comments/' + (id || '') + '/"]')
          .last();
        const href = await link.getAttribute('href');
        if (href) url = href.startsWith('http') ? href : 'https://www.reddit.com' + href;
      } catch (_e) {
        // best effort: fall back to the page url
      }
      result.ok = true;
      result.outcome = 'posted';
      result.url = url;
    } else {
      result.ok = true;
      result.outcome = 'staged';
    }
    console.log(JSON.stringify(result));
  } catch (e) {
    result.ok = false;
    result.outcome = 'error';
    result.error = (e && e.message) ? e.message : String(e);
    console.log(JSON.stringify(result));
  } finally {
    // Detach from CDP and leave the operator's browser + tab open.
    try { if (browser) await browser.close(); } catch (_e) { /* ignore */ }
  }
}

main();

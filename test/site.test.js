import assert from 'node:assert/strict';
import { access, readFile } from 'node:fs/promises';
import { join, sep } from 'node:path';
import { test } from 'node:test';

import '../site/assets/site.js';
import { packageRoot } from '../src/lib/paths.js';

const { effectiveTheme, nextTheme, normalizeTheme, stepFromKey } = globalThis.cwfSite;

const SITE_ROOT = join(packageRoot, 'site');
const SITE_ORIGIN = 'https://fishlikewater.github.io/cowork-flow/';
const PAGE_FILES = ['index.html', 'en/index.html', '404.html'];
const REQUIRED_ASSETS = [
  'assets/site.css',
  'assets/site.js',
  'assets/mark.svg',
  'assets/og-card.svg',
  'assets/og-card.png'
];
const HOSTS = [
  'Codex',
  'Claude Code',
  'OpenCode',
  'ZCode',
  'Qoder',
  'Kimi Code',
  'DeepSeek Harness',
  'Pi'
];

async function readSite(relativePath) {
  return readFile(join(SITE_ROOT, ...relativePath.split('/')), 'utf8');
}

async function readRepo(relativePath) {
  return readFile(join(packageRoot, ...relativePath.split('/')), 'utf8');
}

function tags(html, tagName) {
  const pattern = new RegExp(`<${tagName}\\b[^>]*>`, 'gi');
  return [...html.matchAll(pattern)].map((match) => ({
    raw: match[0],
    attrs: Object.fromEntries(
      [...match[0].matchAll(/([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*"([^"]*)"/g)]
        .map((attribute) => [attribute[1], attribute[2]])
    )
  }));
}

function byId(html) {
  return new Set(
    [...html.matchAll(/\sid="([^"]+)"/g)].map((match) => match[1])
  );
}

function resolveLocalReference(pageFile, reference) {
  const clean = reference.split('#')[0].split('?')[0];
  if (clean === '') return null;
  const siteRoot = 'https://site.local/';
  let target = clean;
  if (target.startsWith('/cowork-flow/')) {
    target = target.slice('/cowork-flow'.length);
  }
  const base = new URL(pageFile, siteRoot);
  const resolved = new URL(target, base);
  assert.equal(resolved.origin, new URL(siteRoot).origin, `unexpected external asset: ${reference}`);
  let path = decodeURIComponent(resolved.pathname).replace(/^\//, '');
  if (path === '' || clean.endsWith('/')) {
    path = `${path}index.html`;
  }
  return path;
}

async function assertLocalReferenceExists(pageFile, reference, label) {
  const target = resolveLocalReference(pageFile, reference);
  if (target === null) return;
  const resolved = join(SITE_ROOT, ...target.split('/'));
  assert.ok(
    resolved === SITE_ROOT || resolved.startsWith(`${SITE_ROOT}${sep}`),
    `${label} escapes site/: ${reference}`
  );
  await access(resolved);
}

function isExternal(reference) {
  return /^[a-z][a-z0-9+.-]*:/i.test(reference);
}

function jobBlock(workflow, name) {
  const marker = `  ${name}:\n`;
  const start = workflow.indexOf(marker);
  assert.notEqual(start, -1, `missing workflow job: ${name}`);
  const remainder = workflow.slice(start + marker.length);
  const next = remainder.search(/^  [A-Za-z0-9_-]+:\n/m);
  return next === -1 ? remainder : remainder.slice(0, next);
}

test('site pages and local assets exist with valid language and metadata', async () => {
  for (const page of PAGE_FILES) {
    await access(join(SITE_ROOT, ...page.split('/')));
  }
  for (const asset of REQUIRED_ASSETS) {
    await access(join(SITE_ROOT, ...asset.split('/')));
  }

  const zh = await readSite('index.html');
  const en = await readSite('en/index.html');
  const notFound = await readSite('404.html');

  assert.match(zh, /^<!doctype html>\n<html lang="zh-CN" data-theme="system">/);
  assert.match(en, /^<!doctype html>\n<html lang="en" data-theme="system">/);
  assert.match(notFound, /^<!doctype html>\n<html lang="zh-CN">/);

  const expectations = [
    [zh, SITE_ORIGIN, 'zh_CN'],
    [en, `${SITE_ORIGIN}en/`, 'en_US']
  ];
  for (const [html, url, locale] of expectations) {
    assert.ok(html.includes(`<link rel="canonical" href="${url}">`));
    assert.ok(html.includes(`<meta property="og:url" content="${url}">`));
    assert.ok(html.includes(`<meta property="og:locale" content="${locale}">`));
    assert.ok(html.includes(`<meta property="og:image" content="${SITE_ORIGIN}assets/og-card.png">`));
    assert.ok(html.includes('<meta name="description" content="'));
    assert.ok(html.includes('<meta name="twitter:card" content="summary_large_image">'));
    assert.ok(html.includes('<link rel="alternate" hreflang="zh-CN" href="https://fishlikewater.github.io/cowork-flow/">'));
    assert.ok(html.includes('<link rel="alternate" hreflang="en" href="https://fishlikewater.github.io/cowork-flow/en/">'));
    assert.ok(html.includes('<link rel="alternate" hreflang="x-default" href="https://fishlikewater.github.io/cowork-flow/">'));
    assert.ok(html.includes('cwf-theme'));
    assert.ok(html.indexOf('cwf-theme') < html.indexOf('assets/site.css'));
  }

  const png = await readFile(join(SITE_ROOT, 'assets', 'og-card.png'));
  assert.deepEqual(
    [...png.subarray(0, 8)],
    [137, 80, 78, 71, 13, 10, 26, 10],
    'og-card.png must be a PNG'
  );
  assert.equal(png.readUInt32BE(16), 1200, 'og-card.png width');
  assert.equal(png.readUInt32BE(20), 630, 'og-card.png height');
  for (const asset of ['assets/mark.svg', 'assets/og-card.svg']) {
    const svg = await readSite(asset);
    assert.match(svg, /<svg\b[^>]*viewBox="[^"]+"/);
  }
  const mark = await readSite('assets/mark.svg');
  assert.doesNotMatch(mark, /currentColor/, 'external SVG must carry its own visible color');
  assert.ok(mark.includes('stroke="#c23a18"'), 'brand mark must keep its dual-theme stroke');
});

test('site references stay local, allowed, and internally consistent', async () => {
  for (const page of PAGE_FILES) {
    const html = await readSite(page);
    const ids = byId(html);
    const tagsInPage = ['a', 'link', 'script', 'img']
      .flatMap((tagName) => tags(html, tagName));

    for (const element of tagsInPage) {
      const reference = element.attrs.href ?? element.attrs.src;
      if (!reference) continue;

      if (reference.startsWith('#')) {
        assert.ok(ids.has(reference.slice(1)), `${page} links to missing anchor ${reference}`);
        continue;
      }

      if (isExternal(reference)) {
        if (element.raw.startsWith('<a ')) {
          assert.ok(
            reference.startsWith('https://github.com/fishlikewater/cowork-flow')
              || reference === 'https://www.npmjs.com/package/cowork-flow',
            `${page} has an unapproved external navigation link: ${reference}`
          );
        } else {
          assert.ok(
            /^https:\/\/fishlikewater\.github\.io\/cowork-flow\/(?:en\/)?$/.test(reference)
              || reference === `${SITE_ORIGIN}assets/og-card.png`,
            `${page} loads an external runtime resource: ${reference}`
          );
        }
        continue;
      }

      if (element.raw.startsWith('<script ')) {
        assert.ok(element.attrs.src, `${page} script must use a local src`);
        assert.equal(
          Object.hasOwn(element.attrs, 'type'),
          false,
          `${page} must load its script as a classic deferred script for file:// use`
        );
        assert.match(element.raw, /\bdefer\b/, `${page} script must be deferred`);
      }
      if (element.raw.startsWith('<img ')) {
        assert.ok(Object.hasOwn(element.attrs, 'alt'), `${page} image is missing alt text`);
      }
      await assertLocalReferenceExists(page, reference, `${page} ${element.raw}`);
    }

    for (const link of tags(html, 'link')) {
      const rel = link.attrs.rel;
      if (rel === 'stylesheet' || rel === 'icon') {
        assert.ok(!isExternal(link.attrs.href ?? ''), `${page} ${rel} must be local`);
      }
    }
  }

  const notFound = await readSite('404.html');
  assert.ok(notFound.includes('<meta name="robots" content="noindex">'));
  assert.ok(notFound.includes('href="/cowork-flow/"'));
  assert.ok(notFound.includes('href="/cowork-flow/en/"'));
});

test('documentation links keep each page in its own language', async () => {
  const docsPrefix = 'https://github.com/fishlikewater/cowork-flow/blob/main/docs/';
  const docsLinks = async (page) => tags(await readSite(page), 'a')
    .map((element) => element.attrs.href ?? '')
    .filter((reference) => reference.startsWith(docsPrefix))
    .sort();

  assert.deepEqual(await docsLinks('index.html'), [
    `${docsPrefix}architecture.md`,
    `${docsPrefix}hosts.md`,
    `${docsPrefix}index.md`
  ]);
  assert.deepEqual(await docsLinks('en/index.html'), [
    `${docsPrefix}architecture.en.md`,
    `${docsPrefix}hosts.en.md`,
    `${docsPrefix}index.en.md`
  ]);
});

test('Chinese and English pages share structure, route tabs, commands, and hosts', async () => {
  const zh = await readSite('index.html');
  const en = await readSite('en/index.html');

  assert.deepEqual([...byId(zh)].sort(), [...byId(en)].sort());
  for (const section of ['why', 'workflow', 'facts', 'hosts', 'start']) {
    assert.ok(byId(zh).has(section), `missing section ${section}`);
    assert.ok(byId(en).has(section), `missing section ${section}`);
  }

  for (const html of [zh, en]) {
    const tabs = tags(html, 'button').filter((element) => element.attrs.role === 'tab');
    const panels = tags(html, 'article').filter((element) => element.attrs.role === 'tabpanel');
    assert.equal(tabs.length, 5);
    assert.equal(panels.length, 5);
    assert.equal(tabs.filter((tab) => tab.attrs['aria-selected'] === 'true').length, 1);
    assert.equal(tabs.filter((tab) => tab.attrs.tabindex === '0').length, 1);
    assert.equal(tabs.filter((tab) => tab.attrs['aria-selected'] === 'false').length, 4);

    for (const [index, tab] of tabs.entries()) {
      const panel = panels[index];
      assert.equal(tab.attrs['aria-controls'], panel.attrs.id);
      assert.equal(panel.attrs['aria-labelledby'], tab.attrs.id);
      assert.equal(panel.attrs.tabindex, '0');
    }

    assert.ok(html.includes('data-route-shell'));
    assert.ok(html.includes('data-theme-toggle'));
    assert.ok(html.includes('data-nav-toggle'));
    assert.ok(html.includes('aria-controls="primary-nav"'));
    assert.ok(html.includes('aria-expanded="false"'));
    assert.ok(html.includes('id="primary-nav"'));
    assert.ok(html.includes('class="skip-link" href="#main"'));
    assert.ok(html.includes('id="main"'));
    assert.ok(html.includes('data-copy-target="cmd-install"'));
    assert.ok(html.includes('data-copy-target="cmd-init"'));
    assert.ok(html.includes('data-copy-target="cmd-next"'));
    for (const host of HOSTS) {
      assert.ok(html.includes(host), `missing host ${host}`);
    }
  }

  const tabControls = (html) => tags(html, 'button')
    .filter((element) => element.attrs.role === 'tab')
    .map((element) => element.attrs['aria-controls']);
  assert.deepEqual(tabControls(zh), tabControls(en));

  const commandText = (html, id) => {
    const match = html.match(new RegExp(`<code id="${id}">([\\s\\S]*?)</code>`));
    assert.ok(match, `missing command ${id}`);
    return match[1].replace(/<[^>]+>/g, '').trim();
  };
  assert.equal(commandText(zh, 'cmd-install'), 'npm install -g cowork-flow');
  assert.equal(commandText(en, 'cmd-install'), commandText(zh, 'cmd-install'));
  assert.equal(
    commandText(zh, 'cmd-init'),
    'cwf project init --host codex --developer alice --dry-run\ncwf project init --host codex --developer alice'
  );
  assert.equal(commandText(en, 'cmd-init'), commandText(zh, 'cmd-init'));
  assert.equal(commandText(zh, 'cmd-next'), './.cowork-flow/run task next');
  assert.equal(commandText(en, 'cmd-next'), commandText(zh, 'cmd-next'));
});

test('site CSS and JavaScript keep accessibility, themes, and offline behavior', async () => {
  const css = await readSite('assets/site.css');
  const js = await readSite('assets/site.js');

  assert.match(css, /--bg:/);
  assert.match(css, /--ink:/);
  assert.match(css, /--accent:/);
  assert.match(css, /:root\[data-theme="dark"\]/);
  assert.match(css, /@media \(prefers-color-scheme: dark\)/);
  assert.match(css, /:focus-visible/);
  assert.match(css, /--route-focus:\s*#a9c6ff/i);
  assert.match(css, /\.workflow :focus-visible\s*\{[^}]*outline-color:\s*var\(--route-focus\)/s);
  assert.match(css, /html:not\(\.has-js\) \.primary-nav\s*\{[^}]*flex-wrap:\s*wrap/s);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
  assert.match(css, /@media \(max-width: 980px\)/);
  assert.match(css, /@media \(max-width: 680px\)/);
  assert.doesNotMatch(css, /@import|@font-face|https?:\/\//i);
  assert.doesNotMatch(js, /https?:\/\/|fetch\s*\(|import\s+.*from\s+['"]https?:/);

  assert.equal(normalizeTheme('light'), 'light');
  assert.equal(normalizeTheme('dark'), 'dark');
  assert.equal(normalizeTheme('system'), 'system');
  assert.equal(normalizeTheme('unexpected'), 'system');
  assert.equal(effectiveTheme('system', true), 'dark');
  assert.equal(effectiveTheme('system', false), 'light');
  assert.equal(effectiveTheme('dark', false), 'dark');
  assert.equal(effectiveTheme('light', true), 'light');
  assert.equal(nextTheme('light', false), 'dark');
  assert.equal(nextTheme('dark', true), 'light');
  assert.equal(nextTheme('system', false), 'dark');
  assert.equal(nextTheme('system', true), 'light');
  assert.equal(stepFromKey('ArrowRight', 4, 5), 0);
  assert.equal(stepFromKey('ArrowLeft', 0, 5), 4);
  assert.equal(stepFromKey('Home', 3, 5), 0);
  assert.equal(stepFromKey('End', 1, 5), 4);
  assert.equal(stepFromKey('Enter', 2, 5), 2);

  assert.match(js, /localStorage/);
  assert.match(js, /matchMedia\('\(prefers-color-scheme: dark\)'\)/);
  assert.match(js, /globalThis\.cwfSite/);
  assert.doesNotMatch(js, /^\s*export\s/m);
  assert.match(js, /aria-selected/);
  assert.match(js, /aria-expanded/);
  assert.match(js, /scrollIntoView/);
  assert.match(js, /document\.execCommand\('copy'\)/);
  assert.match(js, /throw new Error/);
});

test('Pages workflow deploys only site/ from main with official minimal actions', async () => {
  const workflow = (await readRepo('.github/workflows/pages.yml')).replaceAll('\r\n', '\n');

  assert.match(workflow, /^name: Deploy GitHub Pages$/m);
  const trigger = workflow.slice(workflow.indexOf('on:\n'), workflow.indexOf('\njobs:'));
  assert.match(trigger, /^on:\n  push:\n    branches: \[main\]\n    paths:\n      - 'site\/\*\*'\n      - '\.github\/workflows\/pages\.yml'\n  workflow_dispatch:$/m);
  assert.doesNotMatch(trigger, /pull_request|branches:\s*\[[^\]]*dev/);

  const header = workflow.slice(0, workflow.indexOf('\njobs:'));
  assert.match(header, /^permissions:\n  contents: read\n  pages: write\n  id-token: write$/m);
  assert.doesNotMatch(workflow, /write-all|contents: write|actions: write|packages: write/);
  assert.match(workflow, /^concurrency:\n  group: pages\n  cancel-in-progress: true$/m);

  const build = jobBlock(workflow, 'build');
  const deploy = jobBlock(workflow, 'deploy');
  assert.match(build, /runs-on: ubuntu-latest/);
  assert.match(build, /uses: actions\/checkout@v7/);
  assert.match(build, /uses: actions\/configure-pages@v6/);
  assert.match(build, /uses: actions\/upload-pages-artifact@v5/);
  assert.match(build, /\n\s+with:\n\s+path: site(?:\n|$)/);
  assert.doesNotMatch(build, /deploy-pages|npm publish/);

  assert.match(deploy, /needs: build/);
  assert.match(deploy, /runs-on: ubuntu-latest/);
  assert.match(deploy, /environment:\n\s+name: github-pages\n\s+url: \$\{\{ steps\.deployment\.outputs\.page_url \}\}/);
  assert.match(deploy, /uses: actions\/deploy-pages@v5/);
  assert.match(deploy, /id: deployment/);
  assert.doesNotMatch(workflow, /\brun:/);

  const uses = [...workflow.matchAll(/^\s*uses:\s*(\S+)/gm)].map((match) => match[1]);
  assert.deepEqual(uses, [
    'actions/checkout@v7',
    'actions/configure-pages@v6',
    'actions/upload-pages-artifact@v5',
    'actions/deploy-pages@v5'
  ]);
});

test('site test joins test:fast, stays out of npm files, and docs link the site', async () => {
  const packageInfo = JSON.parse(await readRepo('package.json'));
  assert.ok(packageInfo.scripts['test:fast'].split(/\s+/).includes('test/site.test.js'));
  assert.equal(packageInfo.files.includes('site'), false);
  assert.equal(packageInfo.files.some((entry) => entry.startsWith('site/')), false);

  for (const doc of ['README.md', 'README.en.md', 'docs/index.md', 'docs/index.en.md']) {
    const text = await readRepo(doc);
    assert.ok(
      text.includes(SITE_ORIGIN),
      `${doc} must link the GitHub Pages site`
    );
  }

  const changelog = await readRepo('CHANGELOG.md');
  assert.ok(changelog.includes('## [2.10.0] - 2026-12-28'));
  assert.ok(changelog.includes('[2.10.0]: https://github.com/fishlikewater/cowork-flow/compare/v2.9.3...v2.10.0'));
  assert.ok(changelog.includes('GitHub Pages'));
  assert.ok(changelog.includes('主动并行派发'));
  assert.ok(changelog.includes('复核回执'));
});

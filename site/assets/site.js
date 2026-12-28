const THEME_KEY = 'cwf-theme';

function normalizeTheme(value) {
  return value === 'light' || value === 'dark' ? value : 'system';
}

function effectiveTheme(theme, prefersDark) {
  const normalized = normalizeTheme(theme);
  if (normalized === 'system') {
    return prefersDark ? 'dark' : 'light';
  }
  return normalized;
}

function nextTheme(theme, prefersDark) {
  return effectiveTheme(theme, prefersDark) === 'dark' ? 'light' : 'dark';
}

function stepFromKey(key, current, total) {
  if (key === 'ArrowRight') return (current + 1) % total;
  if (key === 'ArrowLeft') return (current - 1 + total) % total;
  if (key === 'Home') return 0;
  if (key === 'End') return total - 1;
  return current;
}

const cwfSite = Object.freeze({
  normalizeTheme,
  effectiveTheme,
  nextTheme,
  stepFromKey
});

if (typeof globalThis !== 'undefined') {
  globalThis.cwfSite = cwfSite;
}

function readTheme() {
  try {
    return normalizeTheme(localStorage.getItem(THEME_KEY));
  } catch {
    return 'system';
  }
}

function saveTheme(theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Storage can be disabled; the theme still applies for this page view.
  }
}

function initTheme() {
  const root = document.documentElement;
  const button = document.querySelector('[data-theme-toggle]');
  if (!button) return;
  const media = window.matchMedia('(prefers-color-scheme: dark)');
  const sync = () => {
    const stored = normalizeTheme(root.dataset.theme);
    const active = effectiveTheme(stored, media.matches);
    button.setAttribute('aria-pressed', String(active === 'dark'));
  };

  button.addEventListener('click', () => {
    const stored = readTheme();
    const next = nextTheme(stored, media.matches);
    root.dataset.theme = next;
    saveTheme(next);
    sync();
  });

  if (media.addEventListener) {
    media.addEventListener('change', sync);
  }
  sync();
}

function initNavigation() {
  const header = document.querySelector('[data-site-header]');
  const toggle = header?.querySelector('[data-nav-toggle]');
  const nav = header?.querySelector('#primary-nav');
  if (!header || !toggle || !nav) return;

  const setOpen = (open) => {
    header.dataset.navOpen = String(open);
    toggle.setAttribute('aria-expanded', String(open));
  };

  toggle.addEventListener('click', () => {
    setOpen(header.dataset.navOpen !== 'true');
  });

  nav.addEventListener('click', (event) => {
    if (event.target instanceof HTMLAnchorElement) {
      setOpen(false);
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && header.dataset.navOpen === 'true') {
      setOpen(false);
      toggle.focus();
    }
  });
}

function initRoute() {
  const shell = document.querySelector('[data-route-shell]');
  if (!shell) return;
  const tabs = [...shell.querySelectorAll('[role="tab"]')];
  const panels = [...shell.querySelectorAll('[role="tabpanel"]')];
  if (tabs.length === 0 || tabs.length !== panels.length) return;

  shell.classList.add('is-enhanced');
  const activate = (index, moveFocus = false, ensureVisible = false) => {
    const bounded = Math.max(0, Math.min(index, tabs.length - 1));
    tabs.forEach((tab, tabIndex) => {
      const selected = tabIndex === bounded;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
    });
    panels.forEach((panel, panelIndex) => {
      panel.hidden = panelIndex !== bounded;
      if (panelIndex === bounded) {
        panel.classList.add('is-enhanced-panel');
      }
    });
    if (ensureVisible) {
      tabs[bounded].scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
    if (moveFocus) tabs[bounded].focus();
  };

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activate(index, false, true));
    tab.addEventListener('keydown', (event) => {
      const next = stepFromKey(event.key, index, tabs.length);
      if (next !== index) {
        event.preventDefault();
        activate(next, true, true);
      }
    });
  });
  activate(0);
}

async function writeClipboard(text) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.append(area);
  area.select();
  const copied = document.execCommand('copy');
  area.remove();
  if (!copied) throw new Error('Clipboard copy was rejected');
}

function initCopy() {
  const buttons = [...document.querySelectorAll('[data-copy-target]')];
  if (buttons.length === 0) return;
  const status = document.querySelector('[data-copy-status]');

  buttons.forEach((button) => {
    button.addEventListener('click', async () => {
      const target = document.getElementById(button.dataset.copyTarget);
      if (!target) return;
      const original = button.textContent;
      try {
        await writeClipboard(target.textContent);
        button.textContent = button.dataset.copiedLabel || original;
        if (status) status.textContent = button.dataset.copiedLabel || '';
      } catch {
        if (status) status.textContent = button.dataset.copyErrorLabel || '';
      }
      window.setTimeout(() => {
        button.textContent = original;
        if (status) status.textContent = '';
      }, 2200);
    });
  });
}

function init() {
  initTheme();
  initNavigation();
  initRoute();
  initCopy();
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
}

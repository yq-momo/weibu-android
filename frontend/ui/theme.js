/* Day / Night theme switcher shared across demo, desktop personal, and Android WebView.
   Operates on the stylesheet's dark-scheme media rules so both Xuan paper and Silk cloth switch together. */
const THEME_STORAGE_KEY = 'weibu-theme-mode';
let themeDarkRules = null;
let currentThemeMode = 'light';
let themeDemoParam = '';

function collectDarkMediaRules() {
  if (themeDarkRules) return themeDarkRules;
  themeDarkRules = [];
  for (const sheet of document.styleSheets) {
    let rules;
    try { rules = sheet.cssRules; } catch { continue; }
    for (const rule of rules) {
      if (rule instanceof CSSMediaRule) {
        const text = (rule.conditionText || rule.media.mediaText || '').trim();
        if (text === '(prefers-color-scheme: dark)' || text === 'all' || text === 'not all') {
          themeDarkRules.push(rule);
        }
      }
    }
  }
  return themeDarkRules;
}

function themeGlyph(mode) {
  if (mode === 'dark') {
    // Warm rising sun — invite switching back to Day Xuan paper
    return `<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="12" cy="12" r="4.2"/>
      <path d="M12 2.8v2.1M12 19.1v2.1M4.8 12H2.7M21.3 12h-2.1M5.6 5.6l1.5 1.5M16.9 16.9l1.5 1.5M18.4 5.6l-1.5 1.5M7.1 16.9l-1.5 1.5"/>
    </svg>`;
  }
  // Quiet crescent moon with a single evening star — invite switching to Night candlelit Xuan
  return `<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">
    <path d="M19.2 14.8A7.6 7.6 0 0 1 9.2 4.8a7.8 7.8 0 1 0 10 10z"/>
    <path d="M17.2 5.2v2.4M16 6.4h2.4" stroke-width="1.45"/>
  </svg>`;
}

function applyThemeMode(mode, { persist = false, announce = false } = {}) {
  const dark = mode === 'dark';
  currentThemeMode = dark ? 'dark' : 'light';
  const rules = collectDarkMediaRules();
  for (const rule of rules) {
    rule.media.mediaText = dark ? 'all' : 'not all';
  }
  document.documentElement.dataset.theme = currentThemeMode;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', dark ? '#110f0d' : '#f3ede0');
  if (themeDemoParam) {
    document.title = dark ? '微步 · 夜间演示' : '微步 · 日间演示';
  }
  const btn = document.getElementById('themeToggle');
  if (btn) {
    const label = dark ? '切换至日间模式' : '切换至夜间模式';
    btn.innerHTML = themeGlyph(currentThemeMode);
    btn.setAttribute('aria-pressed', String(dark));
    btn.setAttribute('aria-label', label);
    btn.setAttribute('title', label);
  }
  if (persist && !themeDemoParam) {
    try { localStorage.setItem(THEME_STORAGE_KEY, currentThemeMode); } catch {}
  }
  if (announce && typeof notify === 'function') {
    notify(dark ? '已切换至夜间模式' : '已切换至日间模式');
  }
}

function syncAppPage() {
  const app = document.getElementById('app');
  if (!app) return;
  const active = (typeof trailState !== 'undefined' && trailState) ? 'trail' : (typeof page !== 'undefined' ? page : 'today');
  app.dataset.page = active;
}

function initTheme() {
  try {
    themeDemoParam = new URLSearchParams(location.search).get('demo') || '';
  } catch {
    themeDemoParam = '';
  }
  collectDarkMediaRules();
  let initial = 'light';
  if (themeDemoParam === 'night') {
    initial = 'dark';
  } else if (themeDemoParam === 'day') {
    initial = 'light';
  } else {
    let saved = '';
    try { saved = localStorage.getItem(THEME_STORAGE_KEY) || ''; } catch {}
    if (saved === 'dark' || saved === 'light') {
      initial = saved;
    } else if (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches) {
      initial = 'dark';
    }
  }
  applyThemeMode(initial, { persist: false, announce: false });
  syncAppPage();

  const btn = document.getElementById('themeToggle');
  if (btn && !btn.dataset.themeBound) {
    btn.dataset.themeBound = 'true';
    btn.addEventListener('click', () => {
      const next = currentThemeMode === 'dark' ? 'light' : 'dark';
      applyThemeMode(next, { persist: true, announce: true });
    });
  }

  // Follow OS scheme changes automatically when no explicit manual preference is stored.
  if (!themeDemoParam && window.matchMedia) {
    const mq = matchMedia('(prefers-color-scheme: dark)');
    const onScheme = (e) => {
      let saved = '';
      try { saved = localStorage.getItem(THEME_STORAGE_KEY) || ''; } catch {}
      if (!saved) applyThemeMode(e.matches ? 'dark' : 'light', { persist: false, announce: false });
    };
    if (mq.addEventListener) mq.addEventListener('change', onScheme);
    else if (mq.addListener) mq.addListener(onScheme);
  }
}

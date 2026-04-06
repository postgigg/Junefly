/**
 * SignalFM Chrome Extension -- Side Panel Controller
 *
 * Handles authentication, signal fetching, rendering, and periodic refresh.
 * Pure vanilla JS, no external dependencies.
 */

'use strict';

// ── Constants ────────────────────────────────────────────────────────────

const DEFAULT_API_URL = 'http://localhost:8000';
const REFRESH_INTERVAL_MINUTES = 5;
const ALARM_NAME = 'signalfm-refresh';

// Probability bar color thresholds (matches prob_bar.html template)
const PROB_COLORS = [
  { min: 65, color: '#00C853' },
  { min: 45, color: '#69F0AE' },
  { min: 30, color: '#FFD740' },
  { min: 15, color: '#FF6D00' },
  { min: 0,  color: '#FF1744' },
];

// ── State ────────────────────────────────────────────────────────────────

let state = {
  apiUrl: DEFAULT_API_URL,
  apiKey: null,
  authenticated: false,
  signals: [],
  accuracy: null,
  tier: 'free',
  limited: false,
  lastUpdate: null,
  connectionStatus: 'loading', // 'connected' | 'error' | 'loading'
};

// ── DOM references ───────────────────────────────────────────────────────

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const dom = {
  statusDot:       $('#status-dot'),
  statusLabel:     $('#status-label'),
  statusTime:      $('#status-time'),
  tierBadge:       $('#tier-badge'),
  loginView:       $('#login-view'),
  feedView:        $('#feed-view'),
  loginForm:       $('#login-form'),
  loginEmail:      $('#login-email'),
  loginPassword:   $('#login-password'),
  loginError:      $('#login-error'),
  loginApiKey:     $('#login-apikey'),
  btnApiKeyLogin:  $('#btn-apikey-login'),
  btnRefresh:      $('#btn-refresh'),
  btnSettings:     $('#btn-settings'),
  settingsMenu:    $('#settings-menu'),
  apiUrlInput:     $('#api-url-input'),
  btnSaveSettings: $('#btn-save-settings'),
  btnOpenDashboard:$('#btn-open-dashboard'),
  btnLogout:       $('#btn-logout'),
  feedLoading:     $('#feed-loading'),
  feedEmpty:       $('#feed-empty'),
  signalsContainer:$('#signals-container'),
  signalCountNum:  $('#signal-count-num'),
  signalLimited:   $('#signal-limited'),
  accuracyBar:     $('#accuracy-bar'),
  accBrier:        $('#acc-brier'),
  accSettled:      $('#acc-settled'),
  accPending:      $('#acc-pending'),
};

// ── Initialization ───────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', async () => {
  await loadStoredState();
  bindEvents();

  if (state.apiKey) {
    showFeed();
    await refreshAll();
  } else {
    showLogin();
    // Attempt health check to verify API is reachable
    await checkHealth();
  }

  // Set up periodic refresh via alarms
  setupAlarm();

  // Listen for alarm triggers from background
  if (chrome.alarms) {
    chrome.alarms.onAlarm.addListener((alarm) => {
      if (alarm.name === ALARM_NAME) {
        refreshAll();
      }
    });
  }
});

// ── Storage ──────────────────────────────────────────────────────────────

async function loadStoredState() {
  try {
    const data = await chrome.storage.local.get(['apiUrl', 'apiKey', 'tier']);
    if (data.apiUrl) {
      state.apiUrl = data.apiUrl;
      dom.apiUrlInput.value = data.apiUrl;
    }
    if (data.apiKey) {
      state.apiKey = data.apiKey;
      state.authenticated = true;
    }
    if (data.tier) {
      state.tier = data.tier;
    }
  } catch (e) {
    console.warn('Failed to load stored state:', e);
  }
}

async function saveToStorage(obj) {
  try {
    await chrome.storage.local.set(obj);
  } catch (e) {
    console.warn('Failed to save to storage:', e);
  }
}

// ── Alarm setup ──────────────────────────────────────────────────────────

function setupAlarm() {
  if (chrome.alarms) {
    chrome.alarms.create(ALARM_NAME, {
      periodInMinutes: REFRESH_INTERVAL_MINUTES,
    });
  }
}

// ── Event binding ────────────────────────────────────────────────────────

function bindEvents() {
  // Login form submit
  dom.loginForm.addEventListener('submit', handleLoginSubmit);

  // API key login
  dom.btnApiKeyLogin.addEventListener('click', handleApiKeyLogin);

  // Refresh button
  dom.btnRefresh.addEventListener('click', () => {
    dom.btnRefresh.classList.add('refreshing');
    refreshAll().finally(() => {
      dom.btnRefresh.classList.remove('refreshing');
    });
  });

  // Settings toggle
  dom.btnSettings.addEventListener('click', (e) => {
    e.stopPropagation();
    dom.settingsMenu.classList.toggle('open');
  });

  // Close settings on outside click
  document.addEventListener('click', (e) => {
    if (!dom.settingsMenu.contains(e.target) && e.target !== dom.btnSettings) {
      dom.settingsMenu.classList.remove('open');
    }
  });

  // Save API URL
  dom.btnSaveSettings.addEventListener('click', async () => {
    const url = dom.apiUrlInput.value.trim().replace(/\/+$/, '');
    if (url) {
      state.apiUrl = url;
      await saveToStorage({ apiUrl: url });
      dom.settingsMenu.classList.remove('open');
      refreshAll();
    }
  });

  // Open dashboard
  dom.btnOpenDashboard.addEventListener('click', () => {
    chrome.tabs.create({ url: `${state.apiUrl}/dashboard` });
    dom.settingsMenu.classList.remove('open');
  });

  // Logout
  dom.btnLogout.addEventListener('click', handleLogout);

  // Allow Enter key in API key field
  dom.loginApiKey.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleApiKeyLogin();
    }
  });
}

// ── View switching ───────────────────────────────────────────────────────

function showLogin() {
  state.authenticated = false;
  dom.loginView.classList.add('active');
  dom.feedView.classList.remove('active');
  dom.tierBadge.style.display = 'none';
}

function showFeed() {
  state.authenticated = true;
  dom.loginView.classList.remove('active');
  dom.feedView.classList.add('active');
  updateTierBadge();
}

function updateTierBadge() {
  if (state.tier && state.tier !== 'free') {
    dom.tierBadge.textContent = state.tier.toUpperCase();
    dom.tierBadge.style.display = '';
  } else if (state.tier === 'free') {
    dom.tierBadge.textContent = 'FREE';
    dom.tierBadge.style.display = '';
  }
}

// ── Authentication ───────────────────────────────────────────────────────

async function handleLoginSubmit(e) {
  e.preventDefault();
  const email = dom.loginEmail.value.trim();
  const password = dom.loginPassword.value;

  if (!email || !password) return;

  hideLoginError();

  try {
    // POST form data to /login endpoint to get session cookie
    const formData = new URLSearchParams();
    formData.append('email', email);
    formData.append('password', password);

    const resp = await fetch(`${state.apiUrl}/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: formData.toString(),
      credentials: 'include',
      redirect: 'manual',
    });

    // The server redirects on success (302 -> /dashboard)
    // With redirect: 'manual', we get an opaque redirect response
    if (resp.type === 'opaqueredirect' || resp.status === 302 || resp.status === 200) {
      // Session cookie is now set. Test that we can access signals.
      const testResp = await fetch(`${state.apiUrl}/api/v1/signals`, {
        credentials: 'include',
      });

      if (testResp.ok) {
        const data = await testResp.json();
        state.tier = data.tier || 'free';
        // We use a sentinel in storage to know we are session-authenticated
        state.apiKey = '__session__';
        await saveToStorage({ apiKey: '__session__', tier: state.tier });
        showFeed();
        await refreshAll();
        notifyBackground('login', { count: data.count });
        return;
      }
    }

    // If we get here, login failed or the response was an error
    if (resp.status === 401) {
      showLoginError('Invalid email or password.');
    } else {
      showLoginError(`Login failed (HTTP ${resp.status}).`);
    }
  } catch (err) {
    showLoginError('Could not reach the API server. Check the URL in settings.');
    console.error('Login error:', err);
  }
}

async function handleApiKeyLogin() {
  const key = dom.loginApiKey.value.trim();
  if (!key) return;

  hideLoginError();

  try {
    const resp = await fetch(`${state.apiUrl}/api/v1/signals`, {
      headers: { 'X-Api-Key': key },
    });

    if (resp.ok) {
      const data = await resp.json();
      state.apiKey = key;
      state.tier = data.tier || 'free';
      await saveToStorage({ apiKey: key, tier: state.tier });
      showFeed();
      await refreshAll();
      notifyBackground('login', { count: data.count });
    } else if (resp.status === 401 || resp.status === 403) {
      showLoginError('Invalid API key.');
    } else {
      showLoginError(`Authentication failed (HTTP ${resp.status}).`);
    }
  } catch (err) {
    showLoginError('Could not reach the API server. Check the URL in settings.');
    console.error('API key login error:', err);
  }
}

async function handleLogout() {
  dom.settingsMenu.classList.remove('open');

  // If session-based, try to call /logout
  if (state.apiKey === '__session__') {
    try {
      await fetch(`${state.apiUrl}/logout`, {
        method: 'POST',
        credentials: 'include',
      });
    } catch (e) {
      // Ignore -- we clear local state regardless
    }
  }

  state.apiKey = null;
  state.authenticated = false;
  state.signals = [];
  state.accuracy = null;
  state.tier = 'free';
  state.lastUpdate = null;

  await chrome.storage.local.remove(['apiKey', 'tier']);
  dom.signalsContainer.innerHTML = '';
  showLogin();
  setStatus('loading', 'Disconnected');
  notifyBackground('logout', {});
}

function showLoginError(msg) {
  dom.loginError.textContent = msg;
  dom.loginError.classList.add('visible');
}

function hideLoginError() {
  dom.loginError.classList.remove('visible');
}

// ── Data fetching ────────────────────────────────────────────────────────

function buildHeaders() {
  const headers = {};
  if (state.apiKey && state.apiKey !== '__session__') {
    headers['X-Api-Key'] = state.apiKey;
  }
  return headers;
}

function buildFetchOptions() {
  const opts = { headers: buildHeaders() };
  // Include cookies for session-based auth
  if (state.apiKey === '__session__') {
    opts.credentials = 'include';
  }
  return opts;
}

async function fetchSignals() {
  const resp = await fetch(
    `${state.apiUrl}/api/v1/signals`,
    buildFetchOptions()
  );

  if (resp.status === 401) {
    // Session expired or API key revoked
    handleLogout();
    throw new Error('Authentication expired');
  }

  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}`);
  }

  return resp.json();
}

async function fetchAccuracy() {
  // Accuracy endpoint is public -- no auth needed, but include anyway
  const resp = await fetch(
    `${state.apiUrl}/api/v1/accuracy`,
    buildFetchOptions()
  );

  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}`);
  }

  return resp.json();
}

async function checkHealth() {
  try {
    const resp = await fetch(`${state.apiUrl}/api/v1/health`);
    if (resp.ok) {
      setStatus('connected', 'API reachable');
    } else {
      setStatus('error', 'API error');
    }
  } catch (e) {
    setStatus('error', 'API unreachable');
  }
}

async function refreshAll() {
  if (!state.apiKey) return;

  setStatus('loading', 'Refreshing...');

  try {
    // Fetch signals and accuracy in parallel
    const [signalsData, accuracyData] = await Promise.all([
      fetchSignals(),
      fetchAccuracy().catch(() => null),
    ]);

    state.signals = signalsData.signals || [];
    state.tier = signalsData.tier || state.tier;
    state.limited = signalsData.limited || false;
    state.lastUpdate = new Date();

    if (accuracyData) {
      state.accuracy = accuracyData;
    }

    renderSignals();
    renderAccuracy();
    updateTierBadge();
    setStatus('connected', 'Connected');
    updateTimestamp();

    // Notify background of signal count for badge
    notifyBackground('update', { count: state.signals.length });

  } catch (err) {
    if (err.message !== 'Authentication expired') {
      setStatus('error', 'Fetch failed');
      console.error('Refresh error:', err);
    }
  }
}

// ── Status bar ───────────────────────────────────────────────────────────

function setStatus(status, label) {
  state.connectionStatus = status;
  dom.statusDot.className = `status-dot status-dot--${status}`;
  dom.statusLabel.textContent = label;
}

function updateTimestamp() {
  if (state.lastUpdate) {
    dom.statusTime.textContent = formatTime(state.lastUpdate);
  }
}

function formatTime(date) {
  const h = date.getHours().toString().padStart(2, '0');
  const m = date.getMinutes().toString().padStart(2, '0');
  const s = date.getSeconds().toString().padStart(2, '0');
  return `${h}:${m}:${s}`;
}

// ── Signal rendering ─────────────────────────────────────────────────────

function renderSignals() {
  dom.feedLoading.style.display = 'none';

  if (state.signals.length === 0) {
    dom.feedEmpty.style.display = '';
    dom.signalsContainer.innerHTML = '';
    dom.signalCountNum.textContent = '0';
    return;
  }

  dom.feedEmpty.style.display = 'none';
  dom.signalCountNum.textContent = state.signals.length.toString();
  dom.signalLimited.style.display = state.limited ? '' : 'none';

  dom.signalsContainer.innerHTML = state.signals.map(renderSignalCard).join('');

  // Bind expand/collapse and horizon tab events
  bindCardEvents();
}

function renderSignalCard(signal) {
  const contract = escapeHtml(signal.contract || '');
  const currentPrice = signal.current_price;
  const priceStr = typeof currentPrice === 'number' ? `$${currentPrice.toFixed(2)}` : '--';
  const isStale = signal.is_stale;
  const dataAsOf = escapeHtml(signal.data_as_of || '');

  // Build horizon data
  const probs = signal.probabilities || {};
  const pointForecasts = signal.point_forecasts || {};
  const confidence = signal.confidence || {};

  // Sort horizons numerically
  const horizonKeys = Object.keys(probs).sort((a, b) => parseInt(a) - parseInt(b));

  // Horizon labels
  const horizonLabels = {
    '1': '1d', '5': '5d', '10': '10d', '20': '20d',
  };

  const horizonTabs = horizonKeys.map((h, i) => {
    const label = horizonLabels[h] || `${h}d`;
    return `<button class="horizon-tab ${i === 0 ? 'active' : ''}"
                    data-horizon="${h}">${label}</button>`;
  }).join('');

  const horizonPanels = horizonKeys.map((h, i) => {
    const hProbs = probs[h] || {};
    const pt = pointForecasts[h];
    const conf = (confidence[h] || 'MEDIUM').toUpperCase();
    const confClass = conf === 'HIGH' ? 'high' : conf === 'LOW' ? 'low' : 'medium';

    // Build probability bars
    const levels = Object.keys(hProbs).sort((a, b) => parseFloat(a) - parseFloat(b));
    const barsHtml = levels.map(level => {
      const prob = hProbs[level];
      const pct = (prob * 100).toFixed(1);
      const pctNum = prob * 100;
      const isCurrent = Math.abs(parseFloat(level) - currentPrice) < 0.5;
      const color = getProbColor(pctNum);

      return `<div class="prob-bar ${isCurrent ? 'prob-bar--current' : ''}">
        <span class="prob-bar__level">$${parseFloat(level).toFixed(0)}</span>
        <div class="prob-bar__track">
          <div class="prob-bar__fill" style="width: ${pct}%; background: ${color};"></div>
        </div>
        <span class="prob-bar__pct">${pct}%</span>
      </div>`;
    }).join('');

    const ptStr = typeof pt === 'number' ? `$${pt.toFixed(2)}` : '--';

    return `<div class="horizon-panel ${i === 0 ? 'active' : ''}" data-horizon="${h}">
      <div class="forecast-row">
        <span class="forecast-row__label">Point forecast</span>
        <span class="forecast-row__value">${ptStr}</span>
      </div>
      <div class="forecast-row">
        <span class="forecast-row__label">Confidence</span>
        <span class="badge badge--${confClass}">${conf}</span>
      </div>
      <div class="prob-bars">${barsHtml}</div>
    </div>`;
  }).join('');

  // Covariates (only available for pro/premium tiers)
  let covHtml = '';
  if (signal.covariates_snapshot && Object.keys(signal.covariates_snapshot).length > 0) {
    const pills = Object.entries(signal.covariates_snapshot).map(([k, v]) => {
      return `<span class="cov-pill">
        <span class="cov-pill__key">${escapeHtml(k)}</span>
        <span class="cov-pill__val">${escapeHtml(String(v))}</span>
      </span>`;
    }).join('');
    covHtml = `<div class="covariates">${pills}</div>`;
  }

  return `<div class="signal-card ${isStale ? 'signal-card--stale' : ''}" data-contract="${contract}">
    <div class="signal-card__header">
      <div class="signal-card__title-row">
        <span class="signal-card__name">${contract}</span>
        <span class="signal-card__price mono">${priceStr}</span>
        <span class="signal-card__expand-icon">&#9660;</span>
      </div>
      <div class="signal-card__meta">
        <span class="signal-card__freshness">${dataAsOf}</span>
        ${isStale ? '<span class="signal-card__stale-tag">STALE</span>' : ''}
      </div>
    </div>
    <div class="signal-card__body">
      <div class="signal-card__body-inner">
        <div class="horizon-tabs">${horizonTabs}</div>
        ${horizonPanels}
        ${covHtml}
      </div>
    </div>
  </div>`;
}

function getProbColor(pct) {
  for (const { min, color } of PROB_COLORS) {
    if (pct >= min) return color;
  }
  return '#FF1744';
}

// ── Card interaction ─────────────────────────────────────────────────────

function bindCardEvents() {
  // Expand/collapse on header click
  document.querySelectorAll('.signal-card__header').forEach(header => {
    header.addEventListener('click', () => {
      const card = header.closest('.signal-card');
      card.classList.toggle('expanded');
    });
  });

  // Horizon tab switching
  document.querySelectorAll('.horizon-tabs').forEach(tabGroup => {
    const tabs = tabGroup.querySelectorAll('.horizon-tab');
    const card = tabGroup.closest('.signal-card__body-inner');
    const panels = card.querySelectorAll('.horizon-panel');

    tabs.forEach(tab => {
      tab.addEventListener('click', (e) => {
        e.stopPropagation();
        const horizon = tab.dataset.horizon;

        // Deactivate all
        tabs.forEach(t => t.classList.remove('active'));
        panels.forEach(p => p.classList.remove('active'));

        // Activate selected
        tab.classList.add('active');
        const panel = card.querySelector(`.horizon-panel[data-horizon="${horizon}"]`);
        if (panel) panel.classList.add('active');
      });
    });
  });
}

// ── Accuracy rendering ───────────────────────────────────────────────────

function renderAccuracy() {
  if (!state.accuracy || !state.accuracy.settled || state.accuracy.settled === 0) {
    dom.accuracyBar.style.display = 'none';
    return;
  }

  dom.accuracyBar.style.display = '';
  dom.accBrier.textContent = state.accuracy.brier_score !== null
    ? state.accuracy.brier_score.toFixed(4)
    : '--';
  dom.accSettled.textContent = state.accuracy.settled.toLocaleString();
  dom.accPending.textContent = state.accuracy.pending.toLocaleString();
}

// ── Background messaging ─────────────────────────────────────────────────

function notifyBackground(type, data) {
  try {
    chrome.runtime.sendMessage({ type, ...data });
  } catch (e) {
    // Background may not be active
  }
}

// ── Utility ──────────────────────────────────────────────────────────────

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

/**
 * Junefly Chrome Extension -- Side Panel Controller
 * Fetches and displays signals. No authentication required.
 */

'use strict';

const DEFAULT_API_URL = 'http://localhost:8080';
const REFRESH_INTERVAL_MINUTES = 5;
const ALARM_NAME = 'junefly-refresh';

const PROB_COLORS = [
  { min: 65, color: '#34d399' },
  { min: 45, color: '#22d3ee' },
  { min: 30, color: '#f59e0b' },
  { min: 15, color: '#fb7185' },
  { min: 0,  color: '#f43f5e' },
];

const CONFIDENCE_KELLY = { HIGH: 0.5, MEDIUM: 1 / 3, LOW: 0.25 };
const MAX_KELLY_FRACTION = 0.25;

let state = {
  apiUrl: DEFAULT_API_URL,
  bankroll: 0,
  signals: [],
  accuracy: null,
  lastUpdate: null,
  connectionStatus: 'loading',
};

const $ = (sel) => document.querySelector(sel);

const dom = {
  statusDot:       $('#status-dot'),
  statusLabel:     $('#status-label'),
  statusTime:      $('#status-time'),
  btnRefresh:      $('#btn-refresh'),
  btnSettings:     $('#btn-settings'),
  settingsMenu:    $('#settings-menu'),
  apiUrlInput:     $('#api-url-input'),
  bankrollInput:   $('#bankroll-input'),
  btnSaveSettings: $('#btn-save-settings'),
  btnOpenDashboard:$('#btn-open-dashboard'),
  feedLoading:     $('#feed-loading'),
  feedEmpty:       $('#feed-empty'),
  signalsContainer:$('#signals-container'),
  signalCountNum:  $('#signal-count-num'),
  accuracyBar:     $('#accuracy-bar'),
  accBrier:        $('#acc-brier'),
  accSettled:      $('#acc-settled'),
  accPending:      $('#acc-pending'),
};

document.addEventListener('DOMContentLoaded', async () => {
  await loadStoredState();
  bindEvents();
  await refreshAll();
  setupAlarm();

  if (chrome.alarms) {
    chrome.alarms.onAlarm.addListener((alarm) => {
      if (alarm.name === ALARM_NAME) refreshAll();
    });
  }
});

async function loadStoredState() {
  try {
    const data = await chrome.storage.local.get(['apiUrl', 'bankroll']);
    if (data.apiUrl) {
      state.apiUrl = data.apiUrl;
      if (dom.apiUrlInput) dom.apiUrlInput.value = data.apiUrl;
    }
    if (data.bankroll != null) {
      state.bankroll = data.bankroll;
      if (dom.bankrollInput) dom.bankrollInput.value = data.bankroll;
    }
  } catch (e) {
    console.warn('Failed to load stored state:', e);
  }
}

function setupAlarm() {
  if (chrome.alarms) {
    chrome.alarms.create(ALARM_NAME, { periodInMinutes: REFRESH_INTERVAL_MINUTES });
  }
}

function bindEvents() {
  if (dom.btnRefresh) {
    dom.btnRefresh.addEventListener('click', () => {
      dom.btnRefresh.classList.add('refreshing');
      refreshAll().finally(() => dom.btnRefresh.classList.remove('refreshing'));
    });
  }

  if (dom.btnSettings) {
    dom.btnSettings.addEventListener('click', (e) => {
      e.stopPropagation();
      dom.settingsMenu.classList.toggle('open');
    });
  }

  document.addEventListener('click', (e) => {
    if (dom.settingsMenu && !dom.settingsMenu.contains(e.target) && e.target !== dom.btnSettings) {
      dom.settingsMenu.classList.remove('open');
    }
  });

  if (dom.btnSaveSettings) {
    dom.btnSaveSettings.addEventListener('click', async () => {
      const url = dom.apiUrlInput.value.trim().replace(/\/+$/, '');
      const bankrollVal = parseFloat(dom.bankrollInput.value);
      if (!isNaN(bankrollVal) && bankrollVal >= 0) {
        state.bankroll = bankrollVal;
      }
      if (url) {
        state.apiUrl = url;
        await chrome.storage.local.set({ apiUrl: url, bankroll: state.bankroll });
        dom.settingsMenu.classList.remove('open');
        refreshAll();
      }
    });
  }

  if (dom.btnOpenDashboard) {
    dom.btnOpenDashboard.addEventListener('click', () => {
      chrome.tabs.create({ url: `${state.apiUrl}/dashboard` });
      if (dom.settingsMenu) dom.settingsMenu.classList.remove('open');
    });
  }
}

async function refreshAll() {
  setStatus('loading', 'Refreshing...');

  try {
    const [signalsData, accuracyData] = await Promise.all([
      fetch(`${state.apiUrl}/api/v1/signals`).then(r => r.json()),
      fetch(`${state.apiUrl}/api/v1/accuracy`).then(r => r.json()).catch(() => null),
    ]);

    state.signals = signalsData.signals || [];
    state.lastUpdate = new Date();
    if (accuracyData) state.accuracy = accuracyData;

    renderSignals();
    renderAccuracy();
    setStatus('connected', 'Connected');
    updateTimestamp();

    try { chrome.runtime.sendMessage({ type: 'update', count: state.signals.length }); } catch {}

  } catch (err) {
    setStatus('error', 'Fetch failed');
    console.error('Refresh error:', err);
  }
}

function setStatus(status, label) {
  state.connectionStatus = status;
  if (dom.statusDot) dom.statusDot.className = `status-dot status-dot--${status}`;
  if (dom.statusLabel) dom.statusLabel.textContent = label;
}

function updateTimestamp() {
  if (state.lastUpdate && dom.statusTime) {
    const d = state.lastUpdate;
    dom.statusTime.textContent = `${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}:${d.getSeconds().toString().padStart(2,'0')}`;
  }
}

function renderSignals() {
  if (dom.feedLoading) dom.feedLoading.style.display = 'none';

  if (state.signals.length === 0) {
    if (dom.feedEmpty) dom.feedEmpty.style.display = '';
    if (dom.signalsContainer) dom.signalsContainer.innerHTML = '';
    if (dom.signalCountNum) dom.signalCountNum.textContent = '0';
    return;
  }

  if (dom.feedEmpty) dom.feedEmpty.style.display = 'none';
  if (dom.signalCountNum) dom.signalCountNum.textContent = state.signals.length.toString();
  if (dom.signalsContainer) dom.signalsContainer.innerHTML = state.signals.map(renderSignalCard).join('');
  bindCardEvents();
}

function renderSignalCard(signal) {
  const contract = escapeHtml(signal.contract || '');
  const currentPrice = signal.current_price;
  const priceStr = typeof currentPrice === 'number' ? `$${currentPrice.toFixed(2)}` : '--';
  const isStale = signal.is_stale;
  const dataAsOf = escapeHtml(signal.data_as_of || '');

  const probs = signal.probabilities || {};
  const pointForecasts = signal.point_forecasts || {};
  const confidence = signal.confidence || {};
  const horizonKeys = Object.keys(probs).sort((a, b) => parseInt(a) - parseInt(b));
  const horizonLabels = { '1': '1d', '5': '5d', '10': '10d', '20': '20d' };

  const horizonTabs = horizonKeys.map((h, i) =>
    `<button class="horizon-tab ${i === 0 ? 'active' : ''}" data-horizon="${h}">${horizonLabels[h] || h + 'd'}</button>`
  ).join('');

  const horizonPanels = horizonKeys.map((h, i) => {
    const hProbs = probs[h] || {};
    const pt = pointForecasts[h];
    const conf = (confidence[h] || 'MEDIUM').toUpperCase();
    const confClass = conf === 'HIGH' ? 'high' : conf === 'LOW' ? 'low' : 'medium';
    const levels = Object.keys(hProbs).sort((a, b) => parseFloat(a) - parseFloat(b));

    const barsHtml = levels.map(level => {
      const prob = hProbs[level];
      const pct = (prob * 100).toFixed(1);
      const isCurrent = Math.abs(parseFloat(level) - currentPrice) < 0.5;
      const color = getProbColor(prob * 100);
      return `<div class="prob-bar ${isCurrent ? 'prob-bar--current' : ''}">
        <span class="prob-bar__level">$${parseFloat(level).toFixed(0)}</span>
        <div class="prob-bar__track"><div class="prob-bar__fill" style="width:${pct}%;background:${color};"></div></div>
        <span class="prob-bar__pct">${pct}%</span>
      </div>`;
    }).join('');

    const ptStr = typeof pt === 'number' ? `$${pt.toFixed(2)}` : '--';

    return `<div class="horizon-panel ${i === 0 ? 'active' : ''}" data-horizon="${h}">
      <div class="forecast-row"><span class="forecast-row__label">Point forecast</span><span class="forecast-row__value">${ptStr}</span></div>
      <div class="forecast-row"><span class="forecast-row__label">Confidence</span><span class="badge badge--${confClass}">${conf}</span></div>
      <div class="prob-bars">${barsHtml}</div>
      ${buildKellyHtml(computeKelly(signal, h))}
    </div>`;
  }).join('');

  let covHtml = '';
  if (signal.covariates_snapshot && Object.keys(signal.covariates_snapshot).length > 0) {
    const pills = Object.entries(signal.covariates_snapshot).map(([k, v]) =>
      `<span class="cov-pill"><span class="cov-pill__key">${escapeHtml(k)}</span><span class="cov-pill__val">${escapeHtml(String(v))}</span></span>`
    ).join('');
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
    <div class="signal-card__body"><div class="signal-card__body-inner">
      <div class="horizon-tabs">${horizonTabs}</div>
      ${horizonPanels}
      ${covHtml}
    </div></div>
  </div>`;
}

function getProbColor(pct) {
  for (const { min, color } of PROB_COLORS) {
    if (pct >= min) return color;
  }
  return '#f43f5e';
}

function bindCardEvents() {
  document.querySelectorAll('.signal-card__header').forEach(header => {
    header.addEventListener('click', () => header.closest('.signal-card').classList.toggle('expanded'));
  });

  document.querySelectorAll('.horizon-tabs').forEach(tabGroup => {
    const tabs = tabGroup.querySelectorAll('.horizon-tab');
    const card = tabGroup.closest('.signal-card__body-inner');
    const panels = card.querySelectorAll('.horizon-panel');

    tabs.forEach(tab => {
      tab.addEventListener('click', (e) => {
        e.stopPropagation();
        tabs.forEach(t => t.classList.remove('active'));
        panels.forEach(p => p.classList.remove('active'));
        tab.classList.add('active');
        const panel = card.querySelector(`.horizon-panel[data-horizon="${tab.dataset.horizon}"]`);
        if (panel) panel.classList.add('active');
      });
    });
  });
}

function renderAccuracy() {
  if (!state.accuracy || !state.accuracy.settled || state.accuracy.settled === 0) {
    if (dom.accuracyBar) dom.accuracyBar.style.display = 'none';
    return;
  }
  if (dom.accuracyBar) dom.accuracyBar.style.display = '';
  if (dom.accBrier) dom.accBrier.textContent = state.accuracy.brier_score != null ? state.accuracy.brier_score.toFixed(4) : '--';
  if (dom.accSettled) dom.accSettled.textContent = state.accuracy.settled.toLocaleString();
  if (dom.accPending) dom.accPending.textContent = state.accuracy.pending.toLocaleString();
}

function computeKelly(signal, horizon) {
  const none = { fraction: 0, dollar: 0, direction: 'HOLD', edge: 0 };
  const currentPrice = signal.current_price;
  const forecast = (signal.point_forecasts || {})[horizon];
  const hProbs = (signal.probabilities || {})[horizon] || {};
  const conf = ((signal.confidence || {})[horizon] || 'MEDIUM').toUpperCase();

  if (!currentPrice || !forecast || Object.keys(hProbs).length === 0 || !state.bankroll) {
    return none;
  }

  const direction = forecast > currentPrice ? 'LONG' : forecast < currentPrice ? 'SHORT' : 'HOLD';
  if (direction === 'HOLD') return none;

  let p = 0;
  for (const [level, prob] of Object.entries(hProbs)) {
    const lvl = parseFloat(level);
    if (direction === 'LONG' && lvl > currentPrice) p += prob;
    if (direction === 'SHORT' && lvl < currentPrice) p += prob;
  }
  p = Math.min(p, 0.99);
  const q = 1 - p;

  const b = Math.abs(forecast - currentPrice) / currentPrice;
  if (b <= 0) return none;

  let fStar = (b * p - q) / b;
  fStar *= (CONFIDENCE_KELLY[conf] || 1 / 3);
  fStar = Math.max(0, Math.min(fStar, MAX_KELLY_FRACTION));

  return { fraction: fStar, dollar: fStar * state.bankroll, direction, edge: b * p - q };
}

function buildKellyHtml(kelly) {
  if (!state.bankroll || state.bankroll <= 0) {
    return '<div class="kelly-no-bankroll">Set bankroll in settings for position sizing</div>';
  }
  if (kelly.direction === 'HOLD' || kelly.dollar <= 0) {
    return `<div class="kelly-row">
      <div class="kelly-row__label"><span class="kelly-row__direction kelly-row__direction--hold">HOLD</span> Kelly Size</div>
      <span class="kelly-row__value kelly-row__value--zero">$0</span>
    </div>`;
  }

  const dir = kelly.direction;
  const dirClass = dir === 'LONG' ? 'long' : 'short';
  const dollarStr = `$${kelly.dollar.toFixed(0)}`;
  const pctStr = `(${(kelly.fraction * 100).toFixed(1)}%)`;

  return `<div class="kelly-row">
    <div class="kelly-row__label">
      <span class="kelly-row__direction kelly-row__direction--${dirClass}">${dir}</span>
      Kelly Size
      <span class="kelly-row__detail">${pctStr}</span>
    </div>
    <span class="kelly-row__value kelly-row__value--positive">${dollarStr}</span>
  </div>`;
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

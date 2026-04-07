/**
 * Junefly Chrome Extension -- Popup Script
 * Quick status view with shortcuts to side panel and dashboard.
 * No authentication required.
 */

'use strict';

const DEFAULT_API_URL = 'http://localhost:8080';

document.addEventListener('DOMContentLoaded', async () => {
  const dotEl = document.getElementById('popup-dot');
  const statusEl = document.getElementById('popup-status');
  const countEl = document.getElementById('popup-count');
  const refreshEl = document.getElementById('popup-refresh');

  try {
    const data = await chrome.storage.local.get([
      'apiUrl', 'lastSignalCount', 'lastBackgroundRefresh',
    ]);

    const apiUrl = data.apiUrl || DEFAULT_API_URL;

    countEl.textContent = data.lastSignalCount != null ? String(data.lastSignalCount) : '--';

    if (data.lastBackgroundRefresh) {
      const d = new Date(data.lastBackgroundRefresh);
      refreshEl.textContent = `${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}`;
    }

    try {
      const resp = await fetch(`${apiUrl}/api/v1/health`);
      if (resp.ok) {
        dotEl.className = 'dot dot--ok';
        statusEl.textContent = 'Connected';
      } else {
        dotEl.className = 'dot dot--err';
        statusEl.textContent = 'API error';
      }
    } catch {
      dotEl.className = 'dot dot--err';
      statusEl.textContent = 'API unreachable';
    }

    document.getElementById('btn-open-panel').addEventListener('click', async () => {
      try {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tab) await chrome.sidePanel.open({ tabId: tab.id });
      } catch (e) {
        console.warn('Could not open side panel:', e);
      }
      window.close();
    });

    document.getElementById('btn-open-dashboard').addEventListener('click', () => {
      chrome.tabs.create({ url: `${apiUrl}/dashboard` });
      window.close();
    });

  } catch (err) {
    statusEl.textContent = 'Error';
    console.error(err);
  }
});

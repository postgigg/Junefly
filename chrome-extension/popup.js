/**
 * SignalFM Chrome Extension -- Popup Script
 *
 * Minimal popup: shows quick status and provides shortcuts to
 * open the side panel or dashboard.
 */

'use strict';

const DEFAULT_API_URL = 'http://localhost:8000';

document.addEventListener('DOMContentLoaded', async () => {
  const dotEl = document.getElementById('popup-dot');
  const statusEl = document.getElementById('popup-status');
  const countEl = document.getElementById('popup-count');
  const refreshEl = document.getElementById('popup-refresh');

  // Load stored state
  try {
    const data = await chrome.storage.local.get([
      'apiUrl', 'apiKey', 'lastSignalCount', 'lastBackgroundRefresh',
    ]);

    const apiUrl = data.apiUrl || DEFAULT_API_URL;

    if (data.apiKey) {
      // Authenticated -- show signal count
      countEl.textContent = data.lastSignalCount != null
        ? String(data.lastSignalCount)
        : '--';

      if (data.lastBackgroundRefresh) {
        const d = new Date(data.lastBackgroundRefresh);
        const h = d.getHours().toString().padStart(2, '0');
        const m = d.getMinutes().toString().padStart(2, '0');
        refreshEl.textContent = `${h}:${m}`;
      }

      // Quick health check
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
    } else {
      dotEl.className = 'dot dot--na';
      statusEl.textContent = 'Not logged in';
      countEl.textContent = '--';
    }

    // Open side panel button
    document.getElementById('btn-open-panel').addEventListener('click', async () => {
      // Use chrome.sidePanel API to open the panel
      try {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tab) {
          await chrome.sidePanel.open({ tabId: tab.id });
        }
      } catch (e) {
        // Fallback: just close popup; panel should already be accessible
        console.warn('Could not programmatically open side panel:', e);
      }
      window.close();
    });

    // Open dashboard button
    document.getElementById('btn-open-dashboard').addEventListener('click', () => {
      chrome.tabs.create({ url: `${apiUrl}/dashboard` });
      window.close();
    });

  } catch (err) {
    statusEl.textContent = 'Error loading state';
    console.error(err);
  }
});

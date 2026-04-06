/**
 * SignalFM Chrome Extension -- Background Service Worker
 *
 * Manages:
 *  - Side panel behavior
 *  - Alarm-based periodic refresh
 *  - Badge icon updates (signal count)
 */

'use strict';

const ALARM_NAME = 'signalfm-refresh';
const REFRESH_INTERVAL_MINUTES = 5;

// ── Side panel setup ─────────────────────────────────────────────────────

// Open side panel when the extension icon is clicked (action click)
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true })
  .catch((err) => console.warn('sidePanel.setPanelBehavior failed:', err));

// ── Alarm setup ──────────────────────────────────────────────────────────

// Create alarm on install / startup
chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(ALARM_NAME, {
    periodInMinutes: REFRESH_INTERVAL_MINUTES,
  });
  // Clear badge on fresh install
  chrome.action.setBadgeText({ text: '' });
  chrome.action.setBadgeBackgroundColor({ color: '#2962FF' });
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(ALARM_NAME, {
    periodInMinutes: REFRESH_INTERVAL_MINUTES,
  });
});

// ── Alarm handler ────────────────────────────────────────────────────────

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== ALARM_NAME) return;

  // Check if we have stored credentials
  try {
    const data = await chrome.storage.local.get(['apiKey', 'apiUrl']);
    if (!data.apiKey) return; // Not logged in

    const apiUrl = data.apiUrl || 'http://localhost:8000';
    const headers = {};

    if (data.apiKey !== '__session__') {
      headers['X-Api-Key'] = data.apiKey;
    }

    const fetchOpts = { headers };
    if (data.apiKey === '__session__') {
      fetchOpts.credentials = 'include';
    }

    const resp = await fetch(`${apiUrl}/api/v1/signals`, fetchOpts);
    if (resp.ok) {
      const result = await resp.json();
      const count = result.count || 0;

      // Update badge with signal count
      chrome.action.setBadgeText({ text: count > 0 ? String(count) : '' });
      chrome.action.setBadgeBackgroundColor({ color: '#2962FF' });

      // Store last known count for comparison
      const prev = await chrome.storage.local.get(['lastSignalCount']);
      const prevCount = prev.lastSignalCount || 0;

      await chrome.storage.local.set({
        lastSignalCount: count,
        lastBackgroundRefresh: new Date().toISOString(),
      });

      // If new signals appeared, update badge color to draw attention
      if (count > prevCount && prevCount > 0) {
        chrome.action.setBadgeBackgroundColor({ color: '#26A69A' });
      }
    }
  } catch (err) {
    console.warn('Background refresh failed:', err);
  }
});

// ── Message handler from side panel ──────────────────────────────────────

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || !message.type) return;

  switch (message.type) {
    case 'login':
      // User just logged in -- update badge
      chrome.action.setBadgeText({
        text: message.count > 0 ? String(message.count) : '',
      });
      chrome.action.setBadgeBackgroundColor({ color: '#2962FF' });
      break;

    case 'logout':
      // User logged out -- clear badge
      chrome.action.setBadgeText({ text: '' });
      break;

    case 'update':
      // Signals refreshed -- update badge count
      chrome.action.setBadgeText({
        text: message.count > 0 ? String(message.count) : '',
      });
      chrome.action.setBadgeBackgroundColor({ color: '#2962FF' });
      break;
  }
});

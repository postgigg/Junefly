/**
 * Junefly Chrome Extension -- Background Service Worker
 * Manages side panel behavior, alarm-based refresh, and badge updates.
 * No authentication required.
 */

'use strict';

const ALARM_NAME = 'junefly-refresh';
const REFRESH_INTERVAL_MINUTES = 5;

chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true })
  .catch((err) => console.warn('sidePanel.setPanelBehavior failed:', err));

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(ALARM_NAME, { periodInMinutes: REFRESH_INTERVAL_MINUTES });
  chrome.action.setBadgeText({ text: '' });
  chrome.action.setBadgeBackgroundColor({ color: '#06b6d4' });
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(ALARM_NAME, { periodInMinutes: REFRESH_INTERVAL_MINUTES });
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== ALARM_NAME) return;

  try {
    const data = await chrome.storage.local.get(['apiUrl']);
    const apiUrl = data.apiUrl || 'http://localhost:8080';

    const resp = await fetch(`${apiUrl}/api/v1/signals`);
    if (resp.ok) {
      const result = await resp.json();
      const count = result.count || 0;

      chrome.action.setBadgeText({ text: count > 0 ? String(count) : '' });
      chrome.action.setBadgeBackgroundColor({ color: '#06b6d4' });

      const prev = await chrome.storage.local.get(['lastSignalCount']);
      const prevCount = prev.lastSignalCount || 0;

      await chrome.storage.local.set({
        lastSignalCount: count,
        lastBackgroundRefresh: new Date().toISOString(),
      });

      if (count > prevCount && prevCount > 0) {
        chrome.action.setBadgeBackgroundColor({ color: '#34d399' });
      }
    }
  } catch (err) {
    console.warn('Background refresh failed:', err);
  }
});

chrome.runtime.onMessage.addListener((message) => {
  if (!message || !message.type) return;
  if (message.type === 'update') {
    chrome.action.setBadgeText({
      text: message.count > 0 ? String(message.count) : '',
    });
    chrome.action.setBadgeBackgroundColor({ color: '#06b6d4' });
  }
});

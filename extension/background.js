/**
 * Background service worker: monitors tab events and communicates with native host.
 */

const NATIVE_HOST_NAME = 'com.neurotab.os';
let nativePort = null;
let isConnected = false;
let stats = {};
let reconnectAttempts = 0;
const MAX_RECONNECT_DELAY = 30000;

// --- Native Messaging ---

function connectNativeHost() {
  try {
    nativePort = chrome.runtime.connectNative(NATIVE_HOST_NAME);
    isConnected = true;
    reconnectAttempts = 0;
    console.log('Connected to native host');

    nativePort.onMessage.addListener((msg) => {
      if (msg.system_memory_percent !== undefined) {
        stats = msg;
      }
    });

    nativePort.onDisconnect.addListener(() => {
      isConnected = false;
      nativePort = null;
      const error = chrome.runtime.lastError?.message || 'unknown';
      console.log('Native host disconnected:', error);

      // Exponential backoff reconnect
      reconnectAttempts++;
      const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), MAX_RECONNECT_DELAY);
      setTimeout(connectNativeHost, delay);
    });
  } catch (e) {
    console.error('Failed to connect to native host:', e);
    reconnectAttempts++;
    const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), MAX_RECONNECT_DELAY);
    setTimeout(connectNativeHost, delay);
  }
}

function sendToNative(msg) {
  if (isConnected && nativePort) {
    try {
      nativePort.postMessage(msg);
    } catch (e) {
      console.error('Send error:', e);
      isConnected = false;
    }
  }
}

// --- Tab Event Tracking ---

function sendTabUpdate(tabId, tab) {
  sendToNative({
    action: 'tab_update',
    tabId: tabId,
    data: {
      active: tab.active,
      audible: tab.audible || false,
      url: tab.url || '',
      title: tab.title || '',
      pinned: tab.pinned || false,
      windowId: tab.windowId,
    }
  });
}

// Tab activated
chrome.tabs.onActivated.addListener(async (activeInfo) => {
  try {
    const tab = await chrome.tabs.get(activeInfo.tabId);
    sendTabUpdate(activeInfo.tabId, tab);

    // Also mark previously active tab in same window as no longer active
    const tabs = await chrome.tabs.query({ windowId: activeInfo.windowId });
    for (const t of tabs) {
      if (t.id !== activeInfo.tabId) {
        sendToNative({
          action: 'tab_update',
          tabId: t.id,
          data: {
            active: false,
            audible: t.audible || false,
            url: t.url || '',
            title: t.title || '',
            pinned: t.pinned || false,
            windowId: t.windowId,
          }
        });
      }
    }
  } catch (e) { /* tab may have been closed */ }
});

// Tab updated
chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status === 'complete' || changeInfo.audible !== undefined || changeInfo.title) {
    sendTabUpdate(tabId, tab);
  }
});

// Tab closed
chrome.tabs.onRemoved.addListener((tabId) => {
  sendToNative({ action: 'tab_removed', tabId: tabId });
});

// Window focus changed — update active state
chrome.windows.onFocusChanged.addListener(async (windowId) => {
  if (windowId === chrome.windows.WINDOW_ID_NONE) return;
  try {
    const tabs = await chrome.tabs.query({ active: true, windowId: windowId });
    for (const tab of tabs) {
      sendTabUpdate(tab.id, tab);
    }
  } catch (e) {}
});

// --- Content Script Messages ---

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!sender.tab) return;

  if (msg.type === 'user_input') {
    sendToNative({
      action: 'tab_input',
      tabId: sender.tab.id,
    });
  } else if (msg.type === 'tab_activity') {
    sendToNative({
      action: 'tab_activity',
      tabId: sender.tab.id,
      data: msg.data,
    });
  } else if (msg.type === 'get_stats') {
    if (isConnected) {
      sendToNative({ action: 'get_stats' });
      sendResponse(stats);
    } else {
      sendResponse({ error: 'Not connected to optimizer' });
    }
    return true;
  }
});

// --- Startup ---

async function syncAllTabs() {
  const tabs = await chrome.tabs.query({});
  for (const tab of tabs) {
    sendTabUpdate(tab.id, tab);
  }
}

connectNativeHost();
syncAllTabs();

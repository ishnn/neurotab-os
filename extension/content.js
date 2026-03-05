/**
 * Content script: detects user interaction, form state, media playback, and DOM changes.
 */

// --- User Input Detection ---
let lastInputTime = 0;
const INPUT_THROTTLE_MS = 2000;

function reportInput() {
  const now = Date.now();
  if (now - lastInputTime > INPUT_THROTTLE_MS) {
    lastInputTime = now;
    chrome.runtime.sendMessage({ type: 'user_input' });
  }
}

document.addEventListener('keydown', reportInput, { passive: true });
document.addEventListener('mousedown', reportInput, { passive: true });
document.addEventListener('scroll', reportInput, { passive: true });
document.addEventListener('touchstart', reportInput, { passive: true });

// --- Form Detection ---
// Detect if user has typed into any form fields (protect from trimming)
let hasFormInput = false;

function detectFormInput() {
  const inputs = document.querySelectorAll('input, textarea, [contenteditable="true"]');
  for (const el of inputs) {
    if (el.tagName === 'TEXTAREA' || el.getAttribute('contenteditable') === 'true') {
      if (el.textContent && el.textContent.length > 0) {
        hasFormInput = true;
        return;
      }
    }
    if (el.value && el.value.length > 0 && el.type !== 'hidden') {
      hasFormInput = true;
      return;
    }
  }
}

// Listen for actual typing into forms
document.addEventListener('input', (e) => {
  if (e.target.matches('input, textarea, [contenteditable]')) {
    hasFormInput = true;
  }
}, { passive: true });

// --- Media Detection ---
function isPlayingMedia() {
  const videos = document.querySelectorAll('video');
  for (const v of videos) {
    if (!v.paused && !v.ended && v.readyState > 2) {
      return true;
    }
  }
  const audios = document.querySelectorAll('audio');
  for (const a of audios) {
    if (!a.paused && !a.ended && a.readyState > 2) {
      return true;
    }
  }
  return false;
}

// --- DOM Fingerprinting ---
let lastDOMHash = null;
let domChangeCount = 0;

function hashDOM() {
  const body = document.body;
  if (!body) return '';

  const parts = [];
  const children = body.children;
  const len = Math.min(children.length, 50); // Cap to avoid perf issues on huge DOMs
  for (let i = 0; i < len; i++) {
    const child = children[i];
    let sig = child.tagName;
    if (child.children.length > 0) {
      sig += `(${child.children.length})`;
    }
    // Include key attributes for better fingerprinting
    const cls = child.className;
    if (cls && typeof cls === 'string') {
      sig += `.${cls.split(' ')[0]}`;
    }
    parts.push(sig);
  }
  return parts.join(',');
}

// Use MutationObserver instead of polling for DOM changes
let mutationCount = 0;
const observer = new MutationObserver((mutations) => {
  mutationCount += mutations.length;
});

observer.observe(document.documentElement, {
  childList: true,
  subtree: true,
  attributes: false,
  characterData: false,
});

// Periodic hash check (supplement to MutationObserver for structural changes)
setInterval(() => {
  const currentHash = hashDOM();
  if (lastDOMHash !== null && currentHash !== lastDOMHash) {
    domChangeCount++;
  }
  lastDOMHash = currentHash;

  // Reset mutation counter periodically
  const currentMutations = mutationCount;
  mutationCount = 0;
  domChangeCount += (currentMutations > 100) ? 1 : 0; // significant mutations = structural change
}, 30000);

lastDOMHash = hashDOM();

// --- Report Activity to Background ---
// Send comprehensive activity report every 10 seconds
setInterval(() => {
  detectFormInput();
  chrome.runtime.sendMessage({
    type: 'tab_activity',
    data: {
      hasFormInput: hasFormInput,
      playingMedia: isPlayingMedia(),
      domChanges: domChangeCount,
    }
  });
}, 10000);

/**
 * Popup UI: displays optimizer stats with improved visuals.
 */

function updateUI(stats) {
  const statusDot = document.getElementById('statusDot');
  const statusText = document.getElementById('statusText');

  if (stats.error) {
    statusDot.className = 'status-dot off';
    statusText.textContent = 'Disconnected';
    return;
  }

  statusDot.className = 'status-dot on';
  statusText.textContent = 'Active';

  // System RAM
  const ramEl = document.getElementById('sysRam');
  const pct = stats.system_memory_percent;
  ramEl.textContent = pct + '%';
  ramEl.className = 'stat-value ' + (pct >= 90 ? 'bad' : pct >= 80 ? 'warn' : 'good');

  // RAM bar
  const bar = document.getElementById('ramBar');
  bar.style.width = pct + '%';
  bar.style.background = pct >= 90 ? '#ff4455' : pct >= 80 ? '#ffaa00' : '#00ff88';

  // Browser memory
  document.getElementById('browserMem').textContent = stats.browser_memory_mb + ' MB';

  // Tab count
  document.getElementById('tabCount').textContent = stats.tracked_renderers;

  // Saved
  document.getElementById('saved').textContent = stats.total_saved_mb + ' MB';

  // Trims
  document.getElementById('trims').textContent = stats.trim_operations;

  // Thrash protection
  const thrashRow = document.getElementById('thrashRow');
  if (stats.thrash_protected > 0) {
    thrashRow.style.display = 'flex';
    document.getElementById('thrash').textContent = stats.thrash_protected;
  } else {
    thrashRow.style.display = 'none';
  }

  // All-time
  if (stats.alltime_saved_mb) {
    document.getElementById('alltime').textContent = 'All-time: ' + stats.alltime_saved_mb + ' MB saved';
  }

  // Lifecycle bar
  const lc = stats.lifecycle || {};
  const total = (lc.active || 0) + (lc.warm || 0) + (lc.cold || 0) + (lc.trimmed || 0);
  const lifecycleBar = document.getElementById('lifecycleBar');
  if (total > 0) {
    lifecycleBar.innerHTML = '';
    for (const [state, cls] of [['active', 'active'], ['warm', 'warm'], ['cold', 'cold'], ['trimmed', 'trimmed']]) {
      if (lc[state]) {
        const div = document.createElement('div');
        div.className = cls;
        div.style.flex = lc[state] / total;
        div.title = `${state}: ${lc[state]}`;
        lifecycleBar.appendChild(div);
      }
    }
  }
}

function fetchStats() {
  chrome.runtime.sendMessage({ type: 'get_stats' }, (response) => {
    if (response) updateUI(response);
  });
}

fetchStats();
setInterval(fetchStats, 2000);

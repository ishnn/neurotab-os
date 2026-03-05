# NeuroTab OS

**Intelligent memory orchestration for modern browsers.**

Turn 50 open tabs into the resource footprint of 5. NeuroTab OS continuously monitors Chromium-based browser processes, scores them by real activity signals, and reclaims memory from inactive tabs using Windows kernel APIs — without closing or suspending them.

![Python](https://img.shields.io/badge/Python-3.8+-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Browsers](https://img.shields.io/badge/Browsers-Chrome%20%7C%20Edge%20%7C%20Brave%20%7C%20Vivaldi-orange)
![License](https://img.shields.io/badge/License-MIT-green)

---

## The Problem

Every browser tab spawns a separate renderer process consuming 50-500MB of RAM. With 30+ tabs open, browsers easily eat 3-6GB. The OS treats all tabs equally — leaving gigabytes locked in tabs you haven't touched in hours.

## What NeuroTab OS Does

A **userspace memory orchestration layer** that sits between your browser and the OS:

1. **Discovers** all Chromium renderer processes via `psutil`
2. **Scores** each by recency, visibility, CPU, user input, memory weight, and network activity
3. **Classifies** into lifecycle states: `Active → Warm → Cold → Trimmed`
4. **Reclaims** memory using Win32 APIs (`SetProcessWorkingSetSizeEx`, `EmptyWorkingSet`) in graduated stages
5. **Protects** tabs playing audio/video, containing form input, or on critical sites (Meet, Zoom, Docs)
6. **Learns** which tabs you switch to frequently and shields them from thrashing

### Real Results

```
Before:  37 renderers | 3,862 MB browser RAM | 86% system RAM
After:   37 renderers |   580 MB browser RAM | 61% system RAM
Saved:   3,282 MB reclaimed — tabs still alive, no reload needed
```

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│          Chrome Extension (optional)             │
│  Tab events, visibility, user input, form state  │
│  Media detection, DOM fingerprinting             │
└──────────────────┬──────────────────────────────┘
                   │ Native Messaging (stdio)
┌──────────────────▼──────────────────────────────┐
│            NeuroTab OS Core (Python)             │
│                                                  │
│  ┌──────────┐ ┌──────────┐ ┌────────────────┐   │
│  │ Monitor  │ │ Scorer   │ │ Lifecycle FSM  │   │
│  │ (psutil) │ │ (6-signal│ │ Active→Warm→   │   │
│  │ +Win32   │ │  scoring)│ │ Cold→Trimmed   │   │
│  └────┬─────┘ └────┬─────┘ └───────┬────────┘   │
│       └─────────────┴───────────────┘            │
│                     │                            │
│  ┌──────────────────▼───────────────────────┐    │
│  │ Trimmer (Win32 Kernel APIs)              │    │
│  │ Soft → Medium → Hard (graduated stages)  │    │
│  └──────────────────────────────────────────┘    │
│                                                  │
│  ┌─────────────┐  ┌───────────────────────┐      │
│  │ Session     │  │ Live Terminal          │      │
│  │ Persistence │  │ Dashboard              │      │
│  └─────────────┘  └───────────────────────┘      │
└──────────────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────┐
│              Windows Kernel APIs                 │
│  SetProcessWorkingSetSizeEx, EmptyWorkingSet     │
│  SetPriorityClass, EnumWindows                   │
└──────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites

- **Windows 10/11**
- **Python 3.8+**
- **A Chromium browser** (Chrome, Edge, Brave, or Vivaldi)

### Installation

```bash
git clone https://github.com/YOUR_USERNAME/neurotab-os.git
cd neurotab-os
pip install -r requirements.txt
```

### Run (Standalone Mode — No Extension Needed)

```bash
python run.py
```

Starts the live terminal dashboard, discovers browser renderer processes, and begins optimizing immediately:

```
  NEUROTAB OS
  ========================================================
  System RAM:   [#####################.........] 72.3%  (11.1GB / 15.4GB)
  Browser RAM:  [####..........................] 14.2%  (2.18GB)

  Renderers: 37  |  Active: 2  Warm: 5  Cold: 18  Trimmed: 12
  Session saved: 1.84GB  |  All-time saved: 12.4GB  |  Trims: 243

  PID      STATE      PRI       RSS    CPU   NET     TREND TITLE
  ----------------------------------------------------------------------------
  33496    ACTIVE   87.3   153.3MB   4.2%   Y stable    GitHub - Repository
  30944    WARM     42.1   114.0MB   0.0%   Y stable    Stack Overflow - How...
  31568    COLD     15.0    23.4MB   0.0%   - shrinking Reddit - Popular
  34280    TRIMMED   9.0     4.1MB   0.0%   - stable    Old Documentation Pa...
  ...

  Uptime: 1h 23m 45s  |  Peak browser: 3.86GB  |  Sessions: 14
  Press Ctrl+C to stop
```

### Run (With Chrome Extension — Full Signals)

For the most accurate optimization, the extension provides tab-level signals (active tab, user input, form state, media playback):

1. **Register the native messaging host:**
   ```bash
   python install_native_host.py
   ```

2. **Load the extension:**
   - Open `chrome://extensions` (or `edge://extensions`)
   - Enable "Developer mode"
   - Click "Load unpacked" and select the `extension/` folder
   - Copy the Extension ID shown on the card

3. **Update the allowed origin:**
   - Open `com.neurotab.os.json` in the project root
   - Replace `YOUR_EXTENSION_ID_HERE` with your actual extension ID
   - Example: `"chrome-extension://abcdef1234567890/"`

4. **Restart the browser.** The extension auto-connects to the optimizer.

---

## How It Works

### Priority Scoring (6 Signals)

Each renderer process is scored 0-100 using weighted signals:

| Signal | Weight | Description |
|--------|--------|-------------|
| **Recency** | 30% | Exponential decay from last activation time |
| **Visibility** | 25% | Active tab = 100, audible = 80, pinned = 30 |
| **CPU** | 15% | Active computation suggests importance |
| **User Input** | 15% | Recent keyboard/mouse/scroll activity |
| **Memory** | 10% | Inverse — heavier processes are deprioritized |
| **Network** | 5% | Active I/O suggests the tab is doing work |

### Lifecycle States

```
Score >= 70  →  ACTIVE   (full resources, normal priority)
Score >= 40  →  WARM     (monitored, trimmed only under pressure)
Score >= 15  →  COLD     (soft-trimmed on cooldown)
Score <  15  →  TRIMMED  (aggressively trimmed, priority lowered)
```

### Graduated Trimming

Instead of a binary trim/don't-trim, the system escalates:

| Stage | API | Effect | When |
|-------|-----|--------|------|
| **Soft** | `SetProcessWorkingSetSizeEx(-1, -1)` | Release unused pages | Cold tabs |
| **Medium** | `EmptyWorkingSet` | Move all pages to standby | Trimmed tabs or moderate pressure |
| **Hard** | `EmptyWorkingSet` + priority lower + working set cap (50MB) | Maximum reclamation | Long-dormant tabs or critical pressure |

When a tab is reactivated, the system **restores** its priority and removes working set constraints. Windows automatically pages memory back from the standby list — no reload needed.

### Memory Pressure Response

| System RAM | Pressure Level | Behavior |
|------------|---------------|----------|
| < 75% | Normal | Only trim COLD and TRIMMED tabs |
| 75-85% | Moderate | Trim COLD + TRIMMED, shorter cooldowns |
| 85-92% | Aggressive | Also trim WARM tabs |
| > 92% | Critical | Trim everything except ACTIVE and protected |

### Protection Rules

These tabs are **never** trimmed:

- Tabs playing audio or video
- Tabs with unsaved form input
- Tabs on critical sites: Google Meet, Zoom, Teams, Discord, Google Docs, Outlook, WhatsApp
- Tabs caught in **anti-thrash** protection (reactivated 3+ times in 2 minutes, shielded for 5 minutes)

### Anti-Thrash Protection

If you keep switching to a tab that was recently trimmed, the system detects the pattern and stops trimming it:

```
Tab reactivated from Cold/Trimmed → Active (3 times in 2 min)
  → Anti-thrash kicks in
  → Tab protected from trimming for 5 minutes
  → Dashboard shows [P] marker
```

---

## Project Structure

```
neurotab-os/
├── run.py                      # Entry point
├── install_native_host.py      # Register native messaging with Chrome/Edge
├── requirements.txt            # Python dependencies (psutil)
│
├── core/
│   ├── config.py               # All tunable parameters
│   ├── monitor.py              # Process discovery, IO tracking, window titles
│   ├── scorer.py               # 6-signal priority scoring
│   ├── lifecycle.py            # State machine with anti-thrash
│   ├── trimmer.py              # Win32 memory APIs (3 trim stages)
│   ├── session.py              # Persistent stats across runs
│   ├── dashboard.py            # Live terminal UI
│   └── main.py                 # Orchestrator loop
│
├── bridge/
│   └── native_messaging.py     # Chrome native messaging protocol
│
└── extension/                  # Chrome/Edge extension (Manifest V3)
    ├── manifest.json
    ├── background.js           # Tab event tracking
    ├── content.js              # User input, form, media, DOM detection
    ├── popup.html              # Extension popup UI
    └── popup.js                # Popup logic
```

---

## Configuration

All parameters are in `core/config.py`. Key tunables:

```python
# How often to scan processes (seconds)
MONITOR_INTERVAL_SEC = 5

# Lifecycle score thresholds (0-100)
THRESHOLD_ACTIVE = 70
THRESHOLD_WARM = 40
THRESHOLD_COLD = 15

# Memory pressure levels (system RAM %)
MEMORY_PRESSURE_THRESHOLD = 75
MEMORY_PRESSURE_AGGRESSIVE = 85
CRITICAL_PRESSURE_THRESHOLD = 92

# Anti-thrash: reactivations in window → protection
THRASH_REACTIVATION_LIMIT = 3   # times in 2 min
THRASH_PROTECTION_SEC = 300     # protect for 5 min

# Supported browsers
CHROME_PROCESS_NAMES = ["chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe"]
```

---

## Supported Browsers

| Browser | Process Name | Status |
|---------|-------------|--------|
| Google Chrome | `chrome.exe` | Fully supported |
| Microsoft Edge | `msedge.exe` | Fully supported |
| Brave | `brave.exe` | Fully supported |
| Vivaldi | `vivaldi.exe` | Fully supported |

All Chromium-based browsers use the same multi-process architecture with `--type=renderer` flags, so NeuroTab OS handles them identically.

---

## How Memory Reclamation Works

NeuroTab OS does **not** close, freeze, or discard tabs. It uses two Windows kernel APIs:

### `SetProcessWorkingSetSizeEx(handle, -1, -1)`
Tells Windows to trim the process's **working set** (physical RAM pages). The OS moves pages to the standby list — still in RAM but available for other processes. When the tab needs them again, they're paged back instantly (no disk I/O unless under extreme pressure).

### `EmptyWorkingSet(handle)`
More aggressive: moves **all** pages to standby. The renderer process continues running, its virtual address space is intact, and all state is preserved. Only physical RAM is released.

### Why This Works Without Breaking Tabs
- The **virtual memory** of the process is untouched — all JS objects, DOM trees, and cached data still exist in the page file
- When the user switches to the tab, Windows **soft-faults** the pages back from standby (sub-millisecond if pages haven't been reused)
- The browser doesn't detect any change — no reload, no "Aw, Snap!" errors
- GPU process is explicitly excluded from trimming to avoid visual glitches

---

## Session Persistence

Stats accumulate across runs in `session_stats.json`:

```json
{
  "total_trims": 1847,
  "total_bytes_saved": 48318382080,
  "sessions": 14,
  "total_runtime_sec": 172800,
  "peak_renderers": 52,
  "peak_browser_memory": 6442450944
}
```

---

## Limitations

- **Windows only** — uses Win32 APIs (`SetProcessWorkingSetSizeEx`, `EmptyWorkingSet`, `SetPriorityClass`). Linux/macOS would need `madvise`/`posix_madvise`.
- **Chromium only** — Firefox uses a different multi-process architecture without per-tab renderer isolation.
- **Cannot trim V8 heap directly** — trimming happens at the OS level (working set), not inside the JavaScript engine.
- **Standalone mode scoring is limited** — without the extension, scoring uses CPU, memory, network I/O, and process age. The extension adds tab-level signals for better accuracy.
- **No special privileges needed** — works with standard user permissions. If the browser runs elevated, the optimizer must also run elevated.

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Cannot open process" warnings | Run the optimizer with the same privilege level as the browser |
| Extension shows "Disconnected" | Verify `install_native_host.py` was run and extension ID is correct in the manifest |
| Tabs reload after trimming | Working set trimming shouldn't cause reloads. Check if the browser's own tab discard is interfering: `chrome://discards` |
| High CPU from optimizer | Increase `MONITOR_INTERVAL_SEC` in config.py (default: 5s) |
| Some renderer PIDs not found | Browser extensions and DevTools also spawn renderers — this is expected |

---

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

Key areas for contribution:
- **Linux/macOS support** — implement `madvise`-based trimming
- **Firefox support** — adapt process discovery for Firefox's architecture
- **Predictive scoring** — ML-based tab importance prediction from browsing patterns
- **System tray UI** — native tray icon with quick stats and controls

---

## License

[MIT](LICENSE)

---

## Acknowledgements

Inspired by the memory management strategies in iOS, macOS, and Android that intelligently manage app lifecycle states to keep devices responsive despite limited RAM. NeuroTab OS brings the same philosophy to browser tab management on desktop.

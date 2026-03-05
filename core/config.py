"""Configuration for NeuroTab OS — intelligent memory orchestration."""

# Scoring weights (must sum to 1.0)
WEIGHT_RECENCY = 0.30
WEIGHT_VISIBILITY = 0.25
WEIGHT_CPU = 0.15
WEIGHT_USER_INPUT = 0.15
WEIGHT_MEMORY = 0.10      # Heavier memory users get slightly lower priority
WEIGHT_NETWORK = 0.05     # Active network = likely doing something useful

# Lifecycle thresholds (priority score 0-100)
THRESHOLD_ACTIVE = 70      # >= 70 → active
THRESHOLD_WARM = 40        # >= 40 → warm
THRESHOLD_COLD = 15        # >= 15 → cold
# < 15 → trimmed

# Timing
MONITOR_INTERVAL_SEC = 5        # How often to check processes
RECENCY_DECAY_MINUTES = 10      # Time constant for recency decay
TRIM_COOLDOWN_SEC = 30          # Min time between trims of same process

# Memory pressure — adaptive curve
MEMORY_PRESSURE_THRESHOLD = 75  # Start mild trimming
MEMORY_PRESSURE_AGGRESSIVE = 85 # Aggressive trimming
CRITICAL_PRESSURE_THRESHOLD = 92 # Emergency: trim everything possible

# Anti-thrash protection
THRASH_WINDOW_SEC = 120         # Look at last 2 minutes
THRASH_REACTIVATION_LIMIT = 3   # If reactivated 3+ times in window, protect it
THRASH_PROTECTION_SEC = 300     # Protect from trimming for 5 minutes

# Gradual trimming stages
TRIM_STAGE_SOFT = "soft"        # SetProcessWorkingSetSizeEx — gentle
TRIM_STAGE_MEDIUM = "medium"    # EmptyWorkingSet — aggressive
TRIM_STAGE_HARD = "hard"        # EmptyWorkingSet + lower priority + constrain working set

# Protected URL patterns (never trim these)
PROTECTED_URL_PATTERNS = [
    "meet.google.com",
    "zoom.us",
    "teams.microsoft.com",
    "discord.com/channels",
    "docs.google.com",
    "outlook.live.com",
    "web.whatsapp.com",
]

# Process matching
CHROME_PROCESS_NAMES = ["chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe"]
RENDERER_CMDLINE_MARKER = "--type=renderer"
GPU_PROCESS_MARKER = "--type=gpu-process"
UTILITY_PROCESS_MARKER = "--type=utility"

# Session persistence
SESSION_FILE = "session_stats.json"

# Dashboard
DASHBOARD_REFRESH_SEC = 2

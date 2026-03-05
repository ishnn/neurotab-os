"""Live terminal dashboard for standalone mode."""

import os
import sys
import time
from core.lifecycle import TabState


def _format_bytes(b: int) -> str:
    if b < 1024:
        return f"{b}B"
    elif b < 1024 * 1024:
        return f"{b / 1024:.0f}KB"
    elif b < 1024 * 1024 * 1024:
        return f"{b / (1024 * 1024):.1f}MB"
    return f"{b / (1024 * 1024 * 1024):.2f}GB"


def _bar(value: float, width: int = 30, fill: str = "#", empty: str = ".") -> str:
    filled = int(value / 100 * width)
    return f"[{fill * filled}{empty * (width - filled)}]"


def _state_char(state: TabState) -> str:
    return {
        TabState.ACTIVE: "A",
        TabState.WARM: "W",
        TabState.COLD: "C",
        TabState.TRIMMED: "T",
    }.get(state, "?")


def _state_label(state: TabState) -> str:
    return state.value.upper().ljust(7)


class Dashboard:
    """Renders a live terminal dashboard."""

    def __init__(self):
        self._start_time = time.time()
        self._last_render = 0

    def render(self, monitor, lifecycle, scorer, session, trimmer):
        """Clear screen and render current state."""
        sys_mem = monitor.get_system_memory()
        lc_stats = lifecycle.get_stats()
        counts = lc_stats['counts']
        total_renderers = len(monitor.renderers)
        browser_mem = monitor.get_total_browser_memory()
        uptime = time.time() - self._start_time

        lines = []
        lines.append("")
        lines.append("  NEUROTAB OS")
        lines.append("  " + "=" * 56)

        # System overview
        ram_pct = sys_mem['percent']
        ram_bar = _bar(ram_pct)
        lines.append(f"  System RAM:   {ram_bar} {ram_pct:.1f}%  ({_format_bytes(sys_mem['used'])} / {_format_bytes(sys_mem['total'])})")

        browser_pct = (browser_mem / sys_mem['total'] * 100) if sys_mem['total'] > 0 else 0
        browser_bar = _bar(browser_pct)
        lines.append(f"  Browser RAM:  {browser_bar} {browser_pct:.1f}%  ({_format_bytes(browser_mem)})")
        lines.append("")

        # Lifecycle summary
        lines.append(f"  Renderers: {total_renderers}  |  "
                     f"Active: {counts.get('active', 0)}  "
                     f"Warm: {counts.get('warm', 0)}  "
                     f"Cold: {counts.get('cold', 0)}  "
                     f"Trimmed: {counts.get('trimmed', 0)}")

        # Savings
        session_saved = lc_stats['session_saved']
        all_time_saved = session.total_saved_mb
        lines.append(f"  Session saved: {_format_bytes(session_saved)}  |  "
                     f"All-time saved: {all_time_saved:.0f}MB  |  "
                     f"Trims: {lc_stats['total_trims']}")

        if lc_stats['thrash_protected'] > 0:
            lines.append(f"  Anti-thrash protected: {lc_stats['thrash_protected']} tabs")

        lines.append("")

        # Per-process table
        renderers = sorted(monitor.renderers.values(), key=lambda r: r.memory_rss, reverse=True)
        lines.append(f"  {'PID':<8} {'STATE':<8} {'PRI':>5} {'RSS':>9} {'CPU':>6} {'NET':>5} {'TREND':>9} {'TITLE'}")
        lines.append("  " + "-" * 76)

        for r in renderers[:25]:  # Top 25
            lc = lifecycle.lifecycles.get(r.pid)
            state_str = _state_label(lc.state) if lc else "NEW    "
            pri = f"{lc.priority:5.1f}" if lc else "  ---"
            net = "  Y" if r.has_network_activity else "  -"
            trend = r.memory_trend.ljust(9)
            title = (r.window_title or "")[:30]
            thrash = " [P]" if (lc and time.time() < lc.thrash_protected_until) else ""

            lines.append(f"  {r.pid:<8} {state_str} {pri} {_format_bytes(r.memory_rss):>9} "
                        f"{r.cpu_percent:5.1f}% {net} {trend} {title}{thrash}")

        if len(renderers) > 25:
            lines.append(f"  ... and {len(renderers) - 25} more")

        lines.append("")

        # Footer
        m, s = divmod(int(uptime), 60)
        h, m = divmod(m, 60)
        lines.append(f"  Uptime: {h}h {m}m {s}s  |  "
                     f"Peak browser: {_format_bytes(monitor.peak_browser_memory)}  |  "
                     f"Sessions: {session.data.get('sessions', 1)}")
        lines.append("  Press Ctrl+C to stop")
        lines.append("")

        # Output
        output = "\n".join(lines)

        # Clear screen
        os.system('cls' if os.name == 'nt' else 'clear')
        sys.stdout.write(output)
        sys.stdout.flush()
        self._last_render = time.time()

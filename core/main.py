"""Main orchestrator: ties together monitoring, scoring, lifecycle, trimming, and dashboard."""

import time
import logging
import threading
import signal
import sys
import psutil

from core.config import (
    MONITOR_INTERVAL_SEC, MEMORY_PRESSURE_THRESHOLD,
    MEMORY_PRESSURE_AGGRESSIVE, CRITICAL_PRESSURE_THRESHOLD,
    DASHBOARD_REFRESH_SEC,
)
from core.monitor import ProcessMonitor
from core.scorer import PriorityScorer
from core.lifecycle import LifecycleManager, TabState
from core.trimmer import MemoryTrimmer
from core.session import SessionStore
from core.dashboard import Dashboard
from bridge.native_messaging import NativeMessagingHost

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    handlers=[logging.FileHandler('optimizer.log')],
)
logger = logging.getLogger('optimizer')


class TabOptimizer:
    """Main optimizer loop that coordinates all components."""

    def __init__(self):
        self.monitor = ProcessMonitor()
        self.scorer = PriorityScorer()
        self.lifecycle = LifecycleManager()
        self.trimmer = MemoryTrimmer()
        self.session = SessionStore()
        self.dashboard = Dashboard()
        self._running = False
        self._native_host = None

    def handle_extension_message(self, msg: dict) -> dict:
        """Process messages from the Chrome extension."""
        action = msg.get('action')

        if action == 'tab_update':
            tab_id = msg['tabId']
            self.scorer.update_tab(tab_id, msg.get('data', {}))
            return {'status': 'ok'}

        elif action == 'tab_removed':
            tab_id = msg['tabId']
            self.scorer.remove_tab(tab_id)
            return {'status': 'ok'}

        elif action == 'tab_input':
            tab_id = msg['tabId']
            if tab_id in self.scorer.tabs:
                self.scorer.tabs[tab_id].last_input = time.time()
            return {'status': 'ok'}

        elif action == 'tab_activity':
            tab_id = msg['tabId']
            data = msg.get('data', {})
            if tab_id in self.scorer.tabs:
                tab = self.scorer.tabs[tab_id]
                tab.has_form_input = data.get('hasFormInput', tab.has_form_input)
                tab.is_playing_media = data.get('playingMedia', tab.is_playing_media)
                tab.dom_change_count = data.get('domChanges', tab.dom_change_count)
            return {'status': 'ok'}

        elif action == 'get_stats':
            return self._get_stats()

        return {'error': f'unknown action: {action}'}

    def _get_stats(self) -> dict:
        sys_mem = self.monitor.get_system_memory()
        lc_stats = self.lifecycle.get_stats()
        return {
            'system_memory_percent': sys_mem['percent'],
            'browser_memory_mb': round(self.monitor.get_total_browser_memory() / (1024 * 1024), 1),
            'tracked_renderers': len(self.monitor.renderers),
            'lifecycle': lc_stats['counts'],
            'total_saved_mb': round(lc_stats['session_saved'] / (1024 * 1024), 1),
            'alltime_saved_mb': round(self.session.total_saved_mb, 1),
            'trim_operations': lc_stats['total_trims'],
            'thrash_protected': lc_stats['thrash_protected'],
        }

    def _pressure_level(self, ram_percent: float) -> str:
        """Determine current memory pressure level."""
        if ram_percent >= CRITICAL_PRESSURE_THRESHOLD:
            return "critical"
        elif ram_percent >= MEMORY_PRESSURE_AGGRESSIVE:
            return "aggressive"
        elif ram_percent >= MEMORY_PRESSURE_THRESHOLD:
            return "moderate"
        return "normal"

    def _tick(self):
        """One optimization cycle."""
        renderers = self.monitor.scan()
        sys_mem = self.monitor.get_system_memory()
        pressure = self._pressure_level(sys_mem['percent'])

        # Update session peaks
        self.session.update_peaks(
            len(renderers),
            self.monitor.get_total_browser_memory()
        )

        # In standalone mode, try to get window titles for identification
        if not self._native_host:
            self.monitor.get_window_titles()

        # Remove lifecycle entries for dead processes
        alive_pids = {r.pid for r in renderers}
        for pid in list(self.lifecycle.lifecycles.keys()):
            if pid not in alive_pids:
                self.lifecycle.remove(pid)

        # Score and update lifecycle for each renderer
        for r in renderers:
            is_protected = self.scorer.is_pid_protected(r.pid)
            priority = self.scorer.score_by_pid(
                r.pid, r.cpu_percent, r.memory_rss, r.has_network_activity
            )
            state = self.lifecycle.update_priority(r.pid, priority, protected=is_protected)

            # Restore priority for active tabs
            if state == TabState.ACTIVE:
                self.trimmer.restore_priority(r.pid)

        # Determine what to trim based on pressure
        trimmable = self.lifecycle.get_trimmable()

        if pressure in ("aggressive", "critical"):
            trimmable.extend(self.lifecycle.get_warm_trimmable())

        # Sort by priority — trim lowest priority first
        trimmable.sort(key=lambda lc: lc.priority)

        for lc in trimmable:
            pid = lc.pid
            if pid not in self.monitor.renderers:
                continue
            if self.monitor.is_gpu_process(pid):
                continue

            renderer = self.monitor.renderers[pid]
            before = renderer.memory_rss

            # Determine trim stage
            if pressure == "critical":
                stage = "hard"
            elif pressure == "aggressive":
                stage = "medium"
            else:
                stage = lc.recommended_trim_stage

            # Apply trim
            success = self.trimmer.trim(pid, stage)

            if success:
                # Re-read memory
                try:
                    after = psutil.Process(pid).memory_info().rss
                except Exception:
                    after = before

                self.lifecycle.record_trim(pid, before, after, stage)
                saved = max(0, before - after)
                if saved > 0:
                    self.session.record_trim(saved)

        # Periodic session save (every 60 ticks ~ 5 min)
        if self.monitor._scan_count % 60 == 0:
            self.session.save()

    def run_standalone(self):
        """Run without extension, with live terminal dashboard."""
        self._running = True
        self.session.increment_sessions()
        logger.info("Starting standalone optimizer")

        def signal_handler(sig, frame):
            self._running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        # Initial scan to warm up CPU percentages
        self.monitor.scan()
        time.sleep(1)

        while self._running:
            try:
                self._tick()
                self.dashboard.render(
                    self.monitor, self.lifecycle, self.scorer,
                    self.session, self.trimmer
                )
                time.sleep(DASHBOARD_REFRESH_SEC)
            except KeyboardInterrupt:
                break
            except Exception as e:
                logger.error(f"Tick error: {e}", exc_info=True)
                time.sleep(MONITOR_INTERVAL_SEC)

        # Cleanup
        self.trimmer.restore_all()
        self.session.save()
        print("\n  Optimizer stopped. Session saved.")
        stats = self._get_stats()
        print(f"  Final: {stats['tracked_renderers']} renderers | "
              f"Saved this session: {stats['total_saved_mb']}MB | "
              f"All-time: {stats['alltime_saved_mb']}MB")

    def run_with_extension(self):
        """Run with Chrome native messaging."""
        self._running = True
        self.session.increment_sessions()

        def optimizer_loop():
            self.monitor.scan()
            time.sleep(1)
            while self._running:
                try:
                    self._tick()
                    time.sleep(MONITOR_INTERVAL_SEC)
                except Exception as e:
                    logger.error(f"Tick error: {e}", exc_info=True)
                    time.sleep(MONITOR_INTERVAL_SEC)

        thread = threading.Thread(target=optimizer_loop, daemon=True)
        thread.start()

        self._native_host = NativeMessagingHost(self.handle_extension_message)
        self._native_host.start()
        self._running = False
        self.trimmer.restore_all()
        self.session.save()


def main():
    optimizer = TabOptimizer()

    if '--native-messaging' in sys.argv:
        optimizer.run_with_extension()
    else:
        optimizer.run_standalone()


if __name__ == '__main__':
    main()

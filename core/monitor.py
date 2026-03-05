"""Process monitor: discovers and tracks browser renderer processes."""

import time
import ctypes
import ctypes.wintypes
import psutil
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from collections import deque
from core.config import CHROME_PROCESS_NAMES, RENDERER_CMDLINE_MARKER, GPU_PROCESS_MARKER, UTILITY_PROCESS_MARKER


@dataclass
class RendererProcess:
    pid: int
    name: str
    memory_rss: int = 0          # bytes
    memory_private: int = 0      # bytes
    cpu_percent: float = 0.0
    create_time: float = 0.0
    last_seen: float = field(default_factory=time.time)
    cmdline: str = ""
    window_title: str = ""
    io_read_bytes: int = 0
    io_write_bytes: int = 0
    io_read_delta: int = 0       # bytes/sec since last scan
    io_write_delta: int = 0
    memory_history: deque = field(default_factory=lambda: deque(maxlen=60))  # last 60 readings

    @property
    def memory_trend(self) -> str:
        """Is memory growing, stable, or shrinking?"""
        if len(self.memory_history) < 5:
            return "unknown"
        recent = list(self.memory_history)[-5:]
        first, last = recent[0], recent[-1]
        diff = last - first
        if diff > 5 * 1024 * 1024:   # growing by >5MB
            return "growing"
        elif diff < -5 * 1024 * 1024:  # shrinking by >5MB
            return "shrinking"
        return "stable"

    @property
    def has_network_activity(self) -> bool:
        return self.io_read_delta > 1024 or self.io_write_delta > 1024  # >1KB/s


class ProcessMonitor:
    """Discovers and tracks Chromium renderer processes."""

    def __init__(self):
        self._renderers: Dict[int, RendererProcess] = {}
        self._browser_pid: Optional[int] = None
        self._gpu_pids: set = set()
        self._last_scan_time: float = 0
        self._scan_count: int = 0
        self._peak_browser_memory: int = 0

    @property
    def renderers(self) -> Dict[int, RendererProcess]:
        return self._renderers

    @property
    def peak_browser_memory(self) -> int:
        return self._peak_browser_memory

    def scan(self) -> List[RendererProcess]:
        """Scan for all browser renderer processes and update stats."""
        now = time.time()
        elapsed = now - self._last_scan_time if self._last_scan_time > 0 else 1.0
        self._last_scan_time = now
        self._scan_count += 1
        alive_pids = set()

        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                info = proc.info
                pname = (info['name'] or '').lower()

                if pname not in CHROME_PROCESS_NAMES:
                    continue

                cmdline = ' '.join(info['cmdline'] or [])

                # Track GPU process (don't trim it)
                if GPU_PROCESS_MARKER in cmdline:
                    self._gpu_pids.add(info['pid'])
                    continue

                # Skip utility processes
                if UTILITY_PROCESS_MARKER in cmdline:
                    continue

                if RENDERER_CMDLINE_MARKER not in cmdline:
                    if '--type=' not in cmdline:
                        self._browser_pid = info['pid']
                    continue

                pid = info['pid']
                alive_pids.add(pid)

                mem_info = proc.memory_info()
                cpu = proc.cpu_percent(interval=0)

                # IO counters for network activity detection
                io_read = 0
                io_write = 0
                try:
                    io = proc.io_counters()
                    io_read = io.read_bytes
                    io_write = io.write_bytes
                except (psutil.AccessDenied, AttributeError):
                    pass

                if pid in self._renderers:
                    r = self._renderers[pid]
                    # Calculate IO deltas
                    if r.io_read_bytes > 0 and elapsed > 0:
                        r.io_read_delta = int((io_read - r.io_read_bytes) / elapsed)
                        r.io_write_delta = int((io_write - r.io_write_bytes) / elapsed)
                    r.io_read_bytes = io_read
                    r.io_write_bytes = io_write
                    r.memory_rss = mem_info.rss
                    r.memory_private = getattr(mem_info, 'private', mem_info.rss)
                    r.cpu_percent = cpu
                    r.last_seen = now
                    r.memory_history.append(mem_info.rss)
                else:
                    r = RendererProcess(
                        pid=pid,
                        name=pname,
                        memory_rss=mem_info.rss,
                        memory_private=getattr(mem_info, 'private', mem_info.rss),
                        cpu_percent=cpu,
                        create_time=proc.create_time(),
                        cmdline=cmdline,
                        io_read_bytes=io_read,
                        io_write_bytes=io_write,
                    )
                    r.memory_history.append(mem_info.rss)
                    self._renderers[pid] = r

            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        # Remove dead processes
        dead = set(self._renderers.keys()) - alive_pids
        for pid in dead:
            del self._renderers[pid]

        # Track peak
        total = self.get_total_browser_memory()
        if total > self._peak_browser_memory:
            self._peak_browser_memory = total

        return list(self._renderers.values())

    def get_window_titles(self):
        """Use Win32 EnumWindows to map PIDs to window titles for standalone mode."""
        pid_titles: Dict[int, str] = {}

        EnumWindows = ctypes.windll.user32.EnumWindows
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        GetWindowText = ctypes.windll.user32.GetWindowTextW
        GetWindowTextLength = ctypes.windll.user32.GetWindowTextLengthW
        IsWindowVisible = ctypes.windll.user32.IsWindowVisible
        GetWindowThreadProcessId = ctypes.windll.user32.GetWindowThreadProcessId

        def callback(hwnd, _):
            if not IsWindowVisible(hwnd):
                return True
            length = GetWindowTextLength(hwnd)
            if length == 0:
                return True

            pid = ctypes.wintypes.DWORD()
            GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pid_val = pid.value

            if pid_val in self._renderers or pid_val == self._browser_pid:
                buf = ctypes.create_unicode_buffer(length + 1)
                GetWindowText(hwnd, buf, length + 1)
                title = buf.value
                if title and title not in ('', 'Default IME', 'MSCTFIME UI'):
                    pid_titles[pid_val] = title
            return True

        try:
            EnumWindows(EnumWindowsProc(callback), 0)
        except Exception:
            pass

        # Map browser main process title to renderers (heuristic)
        if self._browser_pid in pid_titles:
            # The focused tab's title shows on the main browser window
            for r in self._renderers.values():
                if r.cpu_percent > 0 or r.has_network_activity:
                    if not r.window_title:
                        r.window_title = pid_titles.get(self._browser_pid, "")

        for pid, title in pid_titles.items():
            if pid in self._renderers:
                self._renderers[pid].window_title = title

        return pid_titles

    def get_system_memory(self) -> dict:
        """Return system memory stats."""
        vm = psutil.virtual_memory()
        return {
            'total': vm.total,
            'available': vm.available,
            'used': vm.used,
            'percent': vm.percent,
        }

    def get_total_browser_memory(self) -> int:
        """Total RSS across all tracked renderers."""
        return sum(r.memory_rss for r in self._renderers.values())

    def is_gpu_process(self, pid: int) -> bool:
        return pid in self._gpu_pids

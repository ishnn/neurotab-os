"""Session persistence: save/load optimizer stats across runs."""

import json
import os
import time
from core.config import SESSION_FILE


class SessionStore:
    """Persists cumulative stats to disk."""

    def __init__(self, path: str = SESSION_FILE):
        self._path = path
        self._data = {
            'total_trims': 0,
            'total_bytes_saved': 0,
            'sessions': 0,
            'total_runtime_sec': 0,
            'first_run': time.time(),
            'last_run': time.time(),
            'peak_renderers': 0,
            'peak_browser_memory': 0,
        }
        self._session_start = time.time()
        self.load()

    def load(self):
        if os.path.exists(self._path):
            try:
                with open(self._path, 'r') as f:
                    saved = json.load(f)
                self._data.update(saved)
            except (json.JSONDecodeError, IOError):
                pass

    def save(self):
        self._data['last_run'] = time.time()
        self._data['total_runtime_sec'] += time.time() - self._session_start
        self._session_start = time.time()
        try:
            with open(self._path, 'w') as f:
                json.dump(self._data, f, indent=2)
        except IOError:
            pass

    def record_trim(self, bytes_saved: int):
        self._data['total_trims'] += 1
        self._data['total_bytes_saved'] += bytes_saved

    def update_peaks(self, renderers: int, browser_memory: int):
        self._data['peak_renderers'] = max(self._data['peak_renderers'], renderers)
        self._data['peak_browser_memory'] = max(self._data['peak_browser_memory'], browser_memory)

    def increment_sessions(self):
        self._data['sessions'] += 1

    @property
    def data(self) -> dict:
        return self._data.copy()

    @property
    def total_saved_mb(self) -> float:
        return self._data['total_bytes_saved'] / (1024 * 1024)

    @property
    def total_runtime_hours(self) -> float:
        return self._data['total_runtime_sec'] / 3600

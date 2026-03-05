"""Priority scoring for renderer processes."""

import time
import math
from typing import Dict, Optional
from core.config import (
    WEIGHT_RECENCY, WEIGHT_VISIBILITY, WEIGHT_CPU, WEIGHT_USER_INPUT,
    WEIGHT_MEMORY, WEIGHT_NETWORK,
    RECENCY_DECAY_MINUTES, PROTECTED_URL_PATTERNS,
)


class TabInfo:
    """Represents browser-side tab information (from extension)."""

    def __init__(self, tab_id: int, pid: Optional[int] = None):
        self.tab_id = tab_id
        self.pid = pid
        self.is_active = False
        self.is_audible = False
        self.last_activated: float = time.time()
        self.last_input: float = 0.0
        self.url: str = ""
        self.title: str = ""
        self.pinned: bool = False
        self.has_form_input: bool = False
        self.is_playing_media: bool = False
        self.dom_change_count: int = 0

    def update_from_extension(self, data: dict):
        self.is_active = data.get('active', False)
        self.is_audible = data.get('audible', False)
        self.url = data.get('url', self.url)
        self.title = data.get('title', self.title)
        self.pinned = data.get('pinned', False)
        self.has_form_input = data.get('hasFormInput', self.has_form_input)
        self.is_playing_media = data.get('playingMedia', self.is_playing_media)
        self.dom_change_count = data.get('domChanges', self.dom_change_count)
        if data.get('pid'):
            self.pid = data['pid']
        if self.is_active:
            self.last_activated = time.time()

    @property
    def is_protected(self) -> bool:
        """Tabs that should never be trimmed."""
        if self.is_audible or self.is_playing_media:
            return True
        if self.has_form_input:
            return True
        for pattern in PROTECTED_URL_PATTERNS:
            if pattern in self.url:
                return True
        return False


class PriorityScorer:
    """Calculates dynamic priority scores for tabs/processes."""

    def __init__(self):
        self._tab_info: Dict[int, TabInfo] = {}

    @property
    def tabs(self) -> Dict[int, TabInfo]:
        return self._tab_info

    def update_tab(self, tab_id: int, data: dict):
        if tab_id not in self._tab_info:
            self._tab_info[tab_id] = TabInfo(tab_id)
        self._tab_info[tab_id].update_from_extension(data)

    def remove_tab(self, tab_id: int):
        self._tab_info.pop(tab_id, None)

    def score_recency(self, last_activated: float) -> float:
        """Exponential decay based on time since last activation. Returns 0-100."""
        minutes_ago = (time.time() - last_activated) / 60.0
        return 100.0 * math.exp(-minutes_ago / RECENCY_DECAY_MINUTES)

    def score_visibility(self, tab: TabInfo) -> float:
        """Score based on active/audible/protected state. Returns 0-100."""
        if tab.is_active:
            return 100.0
        if tab.is_protected:
            return 90.0
        if tab.is_audible:
            return 80.0
        if tab.pinned:
            return 30.0
        return 0.0

    def score_cpu(self, cpu_percent: float) -> float:
        """Score based on CPU usage. Returns 0-100."""
        return min(100.0, cpu_percent * 10)

    def score_user_input(self, last_input: float) -> float:
        """Score based on recency of user interaction. Returns 0-100."""
        if last_input == 0:
            return 0.0
        minutes_ago = (time.time() - last_input) / 60.0
        return 100.0 * math.exp(-minutes_ago / (RECENCY_DECAY_MINUTES / 2))

    def score_memory(self, memory_rss: int) -> float:
        """Inverse score — heavier processes are lower priority (targets for trimming).
        Returns 0-100 where 100 = lightweight, 0 = memory hog."""
        mb = memory_rss / (1024 * 1024)
        if mb < 50:
            return 100.0
        elif mb < 200:
            return 70.0
        elif mb < 500:
            return 40.0
        return 10.0

    def score_network(self, has_activity: bool) -> float:
        """Network activity suggests tab is doing something useful. Returns 0-100."""
        return 60.0 if has_activity else 0.0

    def calculate_priority(self, tab: TabInfo, cpu_percent: float = 0.0,
                           memory_rss: int = 0, has_network: bool = False) -> float:
        """Calculate composite priority score (0-100)."""
        # Protected tabs always get max priority
        if tab.is_protected:
            return 100.0

        recency = self.score_recency(tab.last_activated)
        visibility = self.score_visibility(tab)
        cpu = self.score_cpu(cpu_percent)
        user_input = self.score_user_input(tab.last_input)
        memory = self.score_memory(memory_rss)
        network = self.score_network(has_network)

        score = (
            WEIGHT_RECENCY * recency +
            WEIGHT_VISIBILITY * visibility +
            WEIGHT_CPU * cpu +
            WEIGHT_USER_INPUT * user_input +
            WEIGHT_MEMORY * memory +
            WEIGHT_NETWORK * network
        )
        return round(score, 2)

    def score_by_pid(self, pid: int, cpu_percent: float = 0.0,
                     memory_rss: int = 0, has_network: bool = False) -> float:
        """Get priority score for a process by PID."""
        for tab in self._tab_info.values():
            if tab.pid == pid:
                return self.calculate_priority(tab, cpu_percent, memory_rss, has_network)
        # No tab info — score based on available signals with lower baseline
        cpu_score = self.score_cpu(cpu_percent)
        mem_score = self.score_memory(memory_rss)
        net_score = self.score_network(has_network)
        return round(
            WEIGHT_CPU * cpu_score +
            WEIGHT_MEMORY * mem_score +
            WEIGHT_NETWORK * net_score +
            5.0,  # small baseline so brand-new tabs aren't immediately trimmed
            2
        )

    def is_pid_protected(self, pid: int) -> bool:
        """Check if a PID maps to a protected tab."""
        for tab in self._tab_info.values():
            if tab.pid == pid:
                return tab.is_protected
        return False

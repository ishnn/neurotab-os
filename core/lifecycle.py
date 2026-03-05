"""Lifecycle state machine for tab processes with anti-thrash protection."""

import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List
from collections import deque
from core.config import (
    THRESHOLD_ACTIVE, THRESHOLD_WARM, THRESHOLD_COLD, TRIM_COOLDOWN_SEC,
    THRASH_WINDOW_SEC, THRASH_REACTIVATION_LIMIT, THRASH_PROTECTION_SEC,
    TRIM_STAGE_SOFT, TRIM_STAGE_MEDIUM, TRIM_STAGE_HARD,
)


class TabState(Enum):
    ACTIVE = "active"
    WARM = "warm"
    COLD = "cold"
    TRIMMED = "trimmed"


@dataclass
class TabLifecycle:
    pid: int
    state: TabState = TabState.ACTIVE
    priority: float = 100.0
    last_trim_time: float = 0.0
    trim_stage: str = ""            # last trim stage applied
    memory_before_trim: int = 0
    memory_after_trim: int = 0
    cumulative_saved: int = 0       # total bytes saved across all trims
    trim_count: int = 0
    transition_time: float = field(default_factory=time.time)
    protected: bool = False

    # Anti-thrash: track reactivation timestamps
    reactivation_times: deque = field(default_factory=lambda: deque(maxlen=20))
    thrash_protected_until: float = 0.0

    @property
    def memory_saved(self) -> int:
        if self.memory_before_trim > 0 and self.memory_after_trim > 0:
            return max(0, self.memory_before_trim - self.memory_after_trim)
        return 0

    @property
    def can_trim(self) -> bool:
        if self.protected:
            return False
        if time.time() < self.thrash_protected_until:
            return False
        return time.time() - self.last_trim_time > TRIM_COOLDOWN_SEC

    @property
    def is_thrashing(self) -> bool:
        """Was this tab reactivated too many times recently?"""
        now = time.time()
        recent = [t for t in self.reactivation_times if now - t < THRASH_WINDOW_SEC]
        return len(recent) >= THRASH_REACTIVATION_LIMIT

    @property
    def recommended_trim_stage(self) -> str:
        """Escalate trim aggressiveness based on how long it's been cold."""
        if self.state == TabState.TRIMMED:
            cold_duration = time.time() - self.transition_time
            if cold_duration > 600:  # >10 min trimmed
                return TRIM_STAGE_HARD
            elif cold_duration > 120:  # >2 min trimmed
                return TRIM_STAGE_MEDIUM
        if self.state == TabState.COLD:
            return TRIM_STAGE_SOFT
        return TRIM_STAGE_SOFT


class LifecycleManager:
    """Manages state transitions with anti-thrash protection."""

    def __init__(self):
        self._lifecycles: Dict[int, TabLifecycle] = {}
        self._total_cumulative_saved: int = 0

    @property
    def lifecycles(self) -> Dict[int, TabLifecycle]:
        return self._lifecycles

    def get_or_create(self, pid: int) -> TabLifecycle:
        if pid not in self._lifecycles:
            self._lifecycles[pid] = TabLifecycle(pid=pid)
        return self._lifecycles[pid]

    def update_priority(self, pid: int, priority: float, protected: bool = False) -> TabState:
        """Update priority and transition state. Tracks reactivations for anti-thrash."""
        lc = self.get_or_create(pid)
        lc.priority = priority
        lc.protected = protected
        old_state = lc.state

        if protected:
            new_state = TabState.ACTIVE
        elif priority >= THRESHOLD_ACTIVE:
            new_state = TabState.ACTIVE
        elif priority >= THRESHOLD_WARM:
            new_state = TabState.WARM
        elif priority >= THRESHOLD_COLD:
            new_state = TabState.COLD
        else:
            new_state = TabState.TRIMMED

        if new_state != old_state:
            # Track reactivation for anti-thrash
            if old_state in (TabState.COLD, TabState.TRIMMED) and new_state == TabState.ACTIVE:
                lc.reactivation_times.append(time.time())
                if lc.is_thrashing:
                    lc.thrash_protected_until = time.time() + THRASH_PROTECTION_SEC

            lc.state = new_state
            lc.transition_time = time.time()

        return lc.state

    def record_trim(self, pid: int, before: int, after: int, stage: str):
        """Record a trim operation's results."""
        lc = self.get_or_create(pid)
        lc.memory_before_trim = before
        lc.memory_after_trim = after
        lc.last_trim_time = time.time()
        lc.trim_stage = stage
        lc.trim_count += 1
        saved = max(0, before - after)
        lc.cumulative_saved += saved
        self._total_cumulative_saved += saved

    def get_trimmable(self) -> List[TabLifecycle]:
        """Return lifecycles that are eligible for trimming."""
        return [
            lc for lc in self._lifecycles.values()
            if lc.state in (TabState.COLD, TabState.TRIMMED) and lc.can_trim
        ]

    def get_warm_trimmable(self) -> List[TabLifecycle]:
        """For pressure situations: warm tabs that can be trimmed."""
        return [
            lc for lc in self._lifecycles.values()
            if lc.state == TabState.WARM and lc.can_trim
        ]

    def remove(self, pid: int):
        self._lifecycles.pop(pid, None)

    def get_stats(self) -> dict:
        counts = {s: 0 for s in TabState}
        session_saved = 0
        total_trims = 0
        thrash_protected = 0
        for lc in self._lifecycles.values():
            counts[lc.state] += 1
            session_saved += lc.cumulative_saved
            total_trims += lc.trim_count
            if time.time() < lc.thrash_protected_until:
                thrash_protected += 1
        return {
            'counts': {s.value: c for s, c in counts.items()},
            'total_memory_saved': self._total_cumulative_saved,
            'session_saved': session_saved,
            'total_trims': total_trims,
            'thrash_protected': thrash_protected,
        }

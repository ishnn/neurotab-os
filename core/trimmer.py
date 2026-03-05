"""Memory trimmer: reclaims RAM via Win32 APIs with gradual trim stages."""

import ctypes
from ctypes import wintypes
import logging
from core.config import TRIM_STAGE_SOFT, TRIM_STAGE_MEDIUM, TRIM_STAGE_HARD

logger = logging.getLogger(__name__)

# Win32 constants
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_SET_QUOTA = 0x0100
PROCESS_SET_INFORMATION = 0x0200
PROCESS_VM_READ = 0x0010
PROCESS_TRIM_ACCESS = PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA
PROCESS_FULL_ACCESS = PROCESS_TRIM_ACCESS | PROCESS_SET_INFORMATION

# Process priority classes
IDLE_PRIORITY_CLASS = 0x00000040
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
NORMAL_PRIORITY_CLASS = 0x00000020
ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000

# Working set limit flags
QUOTA_LIMITS_HARDWS_MIN_ENABLE = 0x00000001
QUOTA_LIMITS_HARDWS_MAX_DISABLE = 0x00000008

kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi


class MemoryTrimmer:
    """Trims working set memory with graduated aggressiveness."""

    def __init__(self):
        self._trim_count = 0
        self._total_bytes_trimmed = 0
        self._lowered_pids: set = set()  # PIDs with lowered priority

    def trim(self, pid: int, stage: str = TRIM_STAGE_SOFT) -> bool:
        """Apply the appropriate trim stage to a process."""
        if stage == TRIM_STAGE_SOFT:
            return self.trim_working_set(pid)
        elif stage == TRIM_STAGE_MEDIUM:
            return self.empty_working_set(pid)
        elif stage == TRIM_STAGE_HARD:
            success = self.empty_working_set(pid)
            self.lower_priority(pid)
            self.constrain_working_set(pid)
            return success
        return False

    def trim_working_set(self, pid: int) -> bool:
        """Gentle trim: tell OS to release pages not actively in use."""
        handle = kernel32.OpenProcess(PROCESS_TRIM_ACCESS, False, pid)
        if not handle:
            return False

        try:
            result = kernel32.SetProcessWorkingSetSizeEx(
                handle,
                ctypes.c_size_t(-1),
                ctypes.c_size_t(-1),
                0
            )
            if result:
                self._trim_count += 1
                logger.debug(f"Soft trim PID {pid}")
            return bool(result)
        finally:
            kernel32.CloseHandle(handle)

    def empty_working_set(self, pid: int) -> bool:
        """Aggressive trim: move all pages to standby list."""
        handle = kernel32.OpenProcess(PROCESS_TRIM_ACCESS, False, pid)
        if not handle:
            return False

        try:
            result = psapi.EmptyWorkingSet(handle)
            if result:
                self._trim_count += 1
                logger.debug(f"EmptyWorkingSet PID {pid}")
            return bool(result)
        finally:
            kernel32.CloseHandle(handle)

    def constrain_working_set(self, pid: int, max_mb: int = 50) -> bool:
        """Set a hard upper limit on working set size."""
        handle = kernel32.OpenProcess(PROCESS_TRIM_ACCESS, False, pid)
        if not handle:
            return False

        try:
            min_size = ctypes.c_size_t(1024 * 1024)       # 1MB min
            max_size = ctypes.c_size_t(max_mb * 1024 * 1024)
            result = kernel32.SetProcessWorkingSetSizeEx(
                handle, min_size, max_size, 0
            )
            return bool(result)
        finally:
            kernel32.CloseHandle(handle)

    def release_working_set_constraint(self, pid: int) -> bool:
        """Remove any working set constraints."""
        handle = kernel32.OpenProcess(PROCESS_TRIM_ACCESS, False, pid)
        if not handle:
            return False

        try:
            # Setting to defaults removes constraints
            result = kernel32.SetProcessWorkingSetSizeEx(
                handle,
                ctypes.c_size_t(0),
                ctypes.c_size_t(0),
                0
            )
            return bool(result)
        finally:
            kernel32.CloseHandle(handle)

    def lower_priority(self, pid: int) -> bool:
        """Lower a process's scheduling priority."""
        handle = kernel32.OpenProcess(PROCESS_SET_INFORMATION, False, pid)
        if not handle:
            return False

        try:
            result = kernel32.SetPriorityClass(handle, BELOW_NORMAL_PRIORITY_CLASS)
            if result:
                self._lowered_pids.add(pid)
            return bool(result)
        finally:
            kernel32.CloseHandle(handle)

    def restore_priority(self, pid: int) -> bool:
        """Restore a process's scheduling priority to normal."""
        if pid not in self._lowered_pids:
            return True  # wasn't lowered

        handle = kernel32.OpenProcess(PROCESS_SET_INFORMATION, False, pid)
        if not handle:
            return False

        try:
            result = kernel32.SetPriorityClass(handle, NORMAL_PRIORITY_CLASS)
            if result:
                self._lowered_pids.discard(pid)
                self.release_working_set_constraint(pid)
            return bool(result)
        finally:
            kernel32.CloseHandle(handle)

    def restore_all(self):
        """Restore all lowered processes on shutdown."""
        for pid in list(self._lowered_pids):
            self.restore_priority(pid)

    @property
    def stats(self) -> dict:
        return {
            'trim_operations': self._trim_count,
            'total_bytes_trimmed': self._total_bytes_trimmed,
            'lowered_priority_count': len(self._lowered_pids),
        }

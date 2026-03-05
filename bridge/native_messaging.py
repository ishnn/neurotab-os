"""Chrome Native Messaging protocol handler.

Chrome sends/receives messages as:
  [4 bytes: uint32 length][JSON payload]
"""

import sys
import json
import struct
import threading
import logging
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class NativeMessagingHost:
    """Handles Chrome native messaging protocol over stdin/stdout."""

    def __init__(self, on_message: Callable[[dict], Optional[dict]]):
        self._on_message = on_message
        self._running = False

    def _read_message(self) -> Optional[dict]:
        """Read a single message from stdin."""
        raw_length = sys.stdin.buffer.read(4)
        if not raw_length or len(raw_length) < 4:
            return None

        length = struct.unpack('<I', raw_length)[0]
        if length > 1024 * 1024:  # 1MB safety limit
            logger.error(f"Message too large: {length} bytes")
            return None

        data = sys.stdin.buffer.read(length)
        if len(data) < length:
            return None

        return json.loads(data.decode('utf-8'))

    def _send_message(self, msg: dict):
        """Send a single message to stdout."""
        encoded = json.dumps(msg).encode('utf-8')
        sys.stdout.buffer.write(struct.pack('<I', len(encoded)))
        sys.stdout.buffer.write(encoded)
        sys.stdout.buffer.flush()

    def start(self):
        """Start listening for messages (blocking)."""
        self._running = True
        logger.info("Native messaging host started")

        while self._running:
            try:
                msg = self._read_message()
                if msg is None:
                    break

                response = self._on_message(msg)
                if response:
                    self._send_message(response)

            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON: {e}")
            except Exception as e:
                logger.error(f"Error processing message: {e}")
                self._send_message({'error': str(e)})

        logger.info("Native messaging host stopped")

    def stop(self):
        self._running = False

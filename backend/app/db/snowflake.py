"""Snowflake-style, time-ordered ID generation for Run primary keys.

Layout (53 bits total, on purpose):

    | 41 bits milliseconds since epoch | 12 bits per-ms sequence |

Why 53 and not the classic 64 bits: Run IDs are serialized to JSON and consumed
by a JavaScript/TypeScript frontend, where every number is an IEEE-754 double.
Integers above ``Number.MAX_SAFE_INTEGER`` (2**53 - 1) silently lose precision,
which would corrupt routing/lookups by id. Capping the layout at 53 bits keeps
ids exact in the browser while still being monotonic, unique and time-sortable.

The 41-bit millisecond field (relative to a 2024 epoch) lasts ~69 years, and the
12-bit sequence allows 4096 ids per millisecond. There is intentionally no
worker-id field: Run rows are only ever created by the single API process, so a
per-process monotonic sequence is collision-free. If this ever needs to scale to
multiple writer nodes, switch ids to strings end-to-end and adopt the full
64-bit snowflake layout (timestamp + worker id + sequence).
"""
from __future__ import annotations
import threading
import time

# 2024-01-01T00:00:00Z in milliseconds.
EPOCH_MS = 1_704_067_200_000
SEQUENCE_BITS = 12
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1


def _now_ms() -> int:
    return int(time.time() * 1000)


class SnowflakeGenerator:
    """Thread-safe generator of monotonic, JS-safe snowflake ids."""

    def __init__(self, *, epoch_ms: int = EPOCH_MS, sequence_bits: int = SEQUENCE_BITS,
                 clock=_now_ms) -> None:
        self.epoch_ms = epoch_ms
        self.sequence_bits = sequence_bits
        self.max_sequence = (1 << sequence_bits) - 1
        self._clock = clock
        self._lock = threading.Lock()
        self._last_ms = -1
        self._sequence = 0

    def next_id(self) -> int:
        with self._lock:
            ts = self._clock()
            # Guard against a backwards clock jump: never go below the last ms.
            if ts < self._last_ms:
                ts = self._last_ms
            if ts == self._last_ms:
                self._sequence = (self._sequence + 1) & self.max_sequence
                if self._sequence == 0:
                    # Sequence exhausted for this millisecond; wait for the next.
                    while ts <= self._last_ms:
                        ts = self._clock()
            else:
                self._sequence = 0
            self._last_ms = ts
            return ((ts - self.epoch_ms) << self.sequence_bits) | self._sequence


_default = SnowflakeGenerator()


def generate_run_id() -> int:
    """Return the next snowflake id (used as the SQLAlchemy default for Run.id)."""
    return _default.next_id()

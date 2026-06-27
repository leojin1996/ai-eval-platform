from app.db.snowflake import SnowflakeGenerator, generate_run_id

JS_MAX_SAFE_INT = (1 << 53) - 1


class ScriptedClock:
    """Returns each scripted value once, then keeps returning the last one."""
    def __init__(self, values):
        self._values = list(values)
        self._i = 0
        self._last = self._values[0]

    def __call__(self) -> int:
        if self._i < len(self._values):
            self._last = self._values[self._i]
            self._i += 1
        return self._last


def test_default_ids_unique_monotonic_and_js_safe():
    ids = [generate_run_id() for _ in range(5000)]
    assert len(set(ids)) == len(ids)                 # all unique
    assert ids == sorted(ids)                        # monotonic increasing
    assert all(0 < i <= JS_MAX_SAFE_INT for i in ids)  # exact in a JS double


def test_sequence_increments_within_same_millisecond():
    gen = SnowflakeGenerator(epoch_ms=0, clock=ScriptedClock([5000]))
    ids = [gen.next_id() for _ in range(4)]
    base = 5000 << gen.sequence_bits
    assert ids == [base, base + 1, base + 2, base + 3]


def test_ids_increase_as_clock_advances():
    gen = SnowflakeGenerator(epoch_ms=0, clock=ScriptedClock([5000, 5001, 5002]))
    a, b, c = gen.next_id(), gen.next_id(), gen.next_id()
    assert a < b < c
    assert b >> gen.sequence_bits == 5001


def test_backwards_clock_does_not_produce_duplicates():
    # Third call reports an earlier ms; ids must stay strictly increasing.
    gen = SnowflakeGenerator(epoch_ms=0, clock=ScriptedClock([5000, 5000, 4000]))
    ids = [gen.next_id() for _ in range(3)]
    assert len(set(ids)) == 3
    assert ids == sorted(ids)


def test_sequence_rollover_waits_for_next_millisecond():
    # 2-bit sequence (max 3 per ms); the 5th id overflows the sequence and must
    # spin to the next millisecond (the 5th call reads the clock twice).
    gen = SnowflakeGenerator(epoch_ms=0, sequence_bits=2,
                             clock=ScriptedClock([1000, 1000, 1000, 1000, 1000, 1001]))
    ids = [gen.next_id() for _ in range(5)]
    assert len(set(ids)) == 5
    assert ids == sorted(ids)
    assert ids[4] >> gen.sequence_bits == 1001

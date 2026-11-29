import unittest
from functools import partial

from neurobrain.capture import Capture, CaptureLoop
from neurobrain.consent import Consent

ALLOWED = Consent(allow=["com.example.fixture.notes"])
AllowedLoop = partial(CaptureLoop, consent=lambda: ALLOWED)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def fixture(text, window=1, bundle="com.example.fixture.notes"):
    return Capture(bundle, window, "Lab Kettle Schedule", text)


class CaptureLoopTests(unittest.TestCase):
    def test_unchanged_text_is_not_saved_twice(self):
        clock = FakeClock()
        feed = [fixture("Descaling runs every 90 days.")] * 2
        saved = []
        loop = AllowedLoop(lambda: feed.pop(0), saved.append, interval=5, clock=clock)
        self.assertTrue(loop.tick())
        clock.now = 10
        self.assertFalse(loop.tick())
        self.assertEqual(loop.drain(), 1)
        self.assertEqual(saved, [fixture("Descaling runs every 90 days.")])

    def test_debounce_skips_reads_inside_the_interval(self):
        clock = FakeClock()
        reads = []
        loop = AllowedLoop(
            lambda: reads.append(1) or fixture(f"v{len(reads)}"),
            lambda _: None,
            interval=5,
            clock=clock,
        )
        loop.tick()
        clock.now = 4.9
        loop.tick()
        self.assertEqual(len(reads), 1)
        clock.now = 5.0
        loop.tick()
        self.assertEqual(len(reads), 2)

    def test_full_queue_drops_oldest_and_counts(self):
        clock = FakeClock()
        texts = [f"fact {i}" for i in range(5)]
        feed = [fixture(t) for t in texts]
        loop = AllowedLoop(
            lambda: feed.pop(0), lambda _: None, interval=0, limit=2, clock=clock
        )
        for _ in texts:
            clock.now += 1
            loop.tick()
        self.assertEqual(loop.dropped, 3)
        self.assertEqual([c.text for c in loop.queue], ["fact 3", "fact 4"])

    def test_same_text_in_another_window_is_saved(self):
        clock = FakeClock()
        feed = [fixture("shared line", window=1), fixture("shared line", window=2)]
        loop = AllowedLoop(
            lambda: feed.pop(0), lambda _: None, interval=0, clock=clock
        )
        self.assertTrue(loop.tick())
        clock.now += 1
        self.assertTrue(loop.tick())
        self.assertEqual(len(loop.queue), 2)

    def test_evicted_window_text_is_saved_when_read_again(self):
        clock = FakeClock()
        feed = [
            fixture("A", window=1),
            fixture("B", window=2),
            fixture("A", window=1),
        ]
        loop = AllowedLoop(
            lambda: feed.pop(0), lambda _: None, interval=0, limit=1, clock=clock
        )
        for _ in range(3):
            clock.now += 1
            self.assertTrue(loop.tick())
        self.assertEqual([c.text for c in loop.queue], ["A"])
        self.assertEqual(loop.dropped, 2)

    def test_limit_below_one_is_rejected(self):
        with self.assertRaises(ValueError):
            AllowedLoop(lambda: None, lambda _: None, limit=0, clock=FakeClock())

    def test_failed_save_keeps_capture_queued_for_retry(self):
        clock = FakeClock()
        feed = [fixture("fact")]
        saved = []
        calls = []

        def store(capture):
            calls.append(capture)
            if len(calls) == 1:
                raise OSError("disk full")
            saved.append(capture)

        loop = AllowedLoop(lambda: feed.pop(0), store, interval=0, clock=clock)
        loop.tick()
        with self.assertRaises(OSError):
            loop.drain()
        self.assertEqual(len(loop.queue), 1)
        self.assertEqual(loop.drain(), 1)
        self.assertEqual(saved, [fixture("fact")])

    def test_clock_going_backwards_does_not_stop_reads(self):
        clock = FakeClock()
        clock.now = 1000
        feed = [fixture("one"), fixture("two")]
        loop = AllowedLoop(
            lambda: feed.pop(0), lambda _: None, interval=5, clock=clock
        )
        self.assertTrue(loop.tick())
        clock.now = 10
        self.assertTrue(loop.tick())

    def test_no_frontmost_allowed_window_returns_nothing(self):
        clock = FakeClock()
        loop = AllowedLoop(lambda: None, lambda _: None, interval=0, clock=clock)
        self.assertFalse(loop.tick())
        self.assertEqual(len(loop.queue), 0)


if __name__ == "__main__":
    unittest.main()

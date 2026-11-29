import unittest

from neurobrain.capture import Capture, CaptureLoop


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
        loop = CaptureLoop(lambda: feed.pop(0), saved.append, interval=5, clock=clock)
        self.assertTrue(loop.tick())
        clock.now = 10
        self.assertFalse(loop.tick())
        self.assertEqual(loop.drain(), 1)
        self.assertEqual(saved, [fixture("Descaling runs every 90 days.")])

    def test_debounce_skips_reads_inside_the_interval(self):
        clock = FakeClock()
        reads = []
        loop = CaptureLoop(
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
        loop = CaptureLoop(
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
        loop = CaptureLoop(
            lambda: feed.pop(0), lambda _: None, interval=0, clock=clock
        )
        self.assertTrue(loop.tick())
        clock.now += 1
        self.assertTrue(loop.tick())
        self.assertEqual(len(loop.queue), 2)

    def test_no_frontmost_allowed_window_returns_nothing(self):
        clock = FakeClock()
        loop = CaptureLoop(lambda: None, lambda _: None, interval=0, clock=clock)
        self.assertFalse(loop.tick())
        self.assertEqual(len(loop.queue), 0)


if __name__ == "__main__":
    unittest.main()

"""R153: report-only timing of the parts inside the composite stage."""
import threading
import unittest
from pathlib import Path

from tools.job_telemetry import PartTimer

ROOT = Path(__file__).resolve().parents[1]


class PartTimerTest(unittest.TestCase):
    def test_parts_are_summed_with_rounds_and_items(self):
        ticks = iter([0.0, 2.0, 2.5, 10.0, 11.0, 12.0])
        timer = PartTimer(clock=lambda: next(ticks))
        lap = timer.lap()
        lap("blends", 4)
        lap("choose")
        lap = timer.lap()
        lap("blends", 3)
        self.assertEqual(timer.header(), "v1;blends=3.0x2/7;choose=0.5x1")

    def test_empty_bad_keys_and_values_change_nothing(self):
        timer = PartTimer()
        self.assertEqual(timer.header(), "v1;status=empty")
        timer.add("Bad Key", 1.0)
        timer.add("blends", "x")
        timer.add("blends", -5.0)
        self.assertEqual(timer.header(), "v1;blends=0.0x1")

    def test_threads_can_add_at_once(self):
        timer = PartTimer()
        threads = [threading.Thread(target=lambda: [timer.add("choose", 0.1) for _ in range(500)]) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(timer.counts["choose"], 2000)

    def test_header_matches_the_web_pattern(self):
        timer = PartTimer()
        for key in ("blends", "choose", "geometry", "rescue"):
            timer.add(key, 12.34, 5)
        self.assertRegex(timer.header(), r"^v1(;[a-z][a-z-]{0,23}=\d{1,6}\.\d(x\d{1,4})?(/\d{1,6})?){1,12}$")


class WiringTest(unittest.TestCase):
    def test_the_swap_job_reports_composite_parts(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        swap = source.split("def process_swap(", 1)[1].split("\ndef ", 1)[0]
        order = [swap.index(marker) for marker in (
            "progress(4)", 'part_lap("blends", len(blends))', "chosen_blend = choose_composite(",
            'part_lap("choose")', 'part_lap("geometry")', 'part_lap("rescue"', 'realism = caches.get("realism")')]
        self.assertEqual(order, sorted(order))
        self.assertIn('composite_parts = caches.get("composite_parts")', swap)
        self.assertIn("composite_parts = PartTimer()  # R153", source)
        self.assertIn('"composite_parts": composite_parts', source)
        self.assertIn('"X-Retake-Composite-Timing": composite_timing', source)
        self.assertIn("X-Retake-Redraw-Worker-Timing, X-Retake-Composite-Timing\"", source)

    def test_timing_never_decides(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        uses = [line for line in source.splitlines() if "composite_parts" in line or "part_lap" in line]
        # Only conditional expressions (``a if b else c``), never an ``if`` statement on the timing.
        self.assertFalse([line for line in uses if line.strip().startswith(("if ", "elif ", "while "))], uses)
        self.assertEqual(len(uses), 9, uses)


if __name__ == "__main__":
    unittest.main()

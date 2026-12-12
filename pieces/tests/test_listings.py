"""The listing is the file: a test for every Printed in Code piece.

Run from the repo root:  python -m unittest discover pieces/tests
"""
import importlib.util
import inspect
import unittest
from pathlib import Path

PIECES = Path(__file__).resolve().parent.parent
FILES = [PIECES / "heartline" / "heartline.py",
         PIECES / "tide" / "tide.py",
         PIECES / "figure-study" / "figure-study.py"]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ListingIsTheFile(unittest.TestCase):

    def test_listing_matches_file(self):
        for path in FILES:
            with self.subTest(piece=path.name):
                piece = load(path)
                lines = path.read_text("utf-8").splitlines()
                printed = piece.listing_text(piece.listing_lines())
                self.assertEqual(len(printed), len(lines))
                for n, (shown, real) in enumerate(zip(printed, lines), 1):
                    self.assertEqual(shown, f"{n:3d} {real}")

    def test_panel_renders_every_line(self):
        for path in FILES:
            with self.subTest(piece=path.name):
                piece = load(path)
                lines = piece.listing_lines()
                strip = piece.build_listing(lines)
                self.assertGreaterEqual(strip.shape[0], len(lines) * piece.PITCH)
                last = (len(lines) - 1) * piece.PITCH
                band = strip[last:last + piece.PITCH]
                self.assertGreater(band.sum(), 0, "the last line was not printed")

    def test_lines_fit_a_phone(self):
        for path in FILES:
            with self.subTest(piece=path.name):
                for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
                    self.assertLessEqual(len(line), 64, f"line {n} is too long")

    def test_marker_points_at_the_running_phase(self):
        for path in FILES:
            with self.subTest(piece=path.name):
                piece = load(path)
                lines = path.read_text("utf-8").splitlines()
                for _, phase in piece.PHASES:
                    first, last = piece.line_range(phase)
                    self.assertTrue(lines[first - 1].startswith(f"def {phase.__name__}("))
                    source = inspect.getsource(phase).splitlines()
                    self.assertEqual(lines[first - 1:last], source)


if __name__ == "__main__":
    unittest.main()

import math
import os
import unittest

import sheep

# Poses a routine needs beyond stand (every routine may stand), by routine name.
NEEDS = {"graze": {"graze", "walk"}, "wander": {"walk"}, "lie": {"lie"}, "front": {"front"}, "lookback": {"lookback"},
         "shake": {"shake"}, "scratch": {"scratch"}, "buck": {"buck"}, "butt": {"butt"}, "frolic": {"hop"},
         "follow": {"walk"}, "stand": set()}


def built():
    """{(kind, pose): frame count} as found in sheep.dat, both directions present and the right size."""
    frames = sheep.read_pack()
    counts = {}
    for (kind, pose, i, d), (w, h, px) in frames.items():
        assert len(px) == w * h * 4, (kind, pose, i, d)
        if d == 1:
            assert (kind, pose, i, -1) in frames, (kind, pose, i)
            counts[(kind, pose)] = counts.get((kind, pose), 0) + 1
    return counts


class Assets(unittest.TestCase):
    def test_every_pose_a_routine_uses_is_built(self):
        counts = built()
        for kind in sheep.FLOCK:
            for routine in sheep.ROUTINES[kind]:
                self.assertTrue(hasattr(sheep.Sheep, routine), routine)
                for pose in NEEDS[routine] | {"stand"}:
                    self.assertIn((kind, pose), counts, f"{kind} {routine} needs {pose}")
            self.assertIn((kind, sheep.JUMP[kind]), counts, f"{kind} jumps when clicked")
        self.assertTrue(os.path.exists(sheep.WALLPAPER))


class Pasture(unittest.TestCase):
    def test_sheep_stay_in_the_pasture(self):
        farm = sheep.Farm.__new__(sheep.Farm)  # just the geometry, no windows
        farm.screen, farm.area, farm.w, farm.h = (1920, 1080), (0, 0, 1920, 1040), 1920, 1040
        poly = farm.pasture
        edges = list(zip(poly, poly[1:] + poly[:1]))

        def on_or_in(x, y):
            return sheep.inside(poly, x, y) or min(
                math.hypot(*(p - q for p, q in zip(sheep.nearest_on(a, b, x, y), (x, y)))) for a, b in edges) < 1

        for x, y in ((-500, -500), (5000, 5000), (960, 0), (960, 1000), (1700, 640), (1100, 600), (40, 700)):
            cx, cy = farm.clamp(x, y)
            self.assertTrue(on_or_in(cx, cy) and 80 <= cx <= 1840, (x, y, cx, cy))
        self.assertEqual(farm.clamp(700, 750), (700, 750))  # already in the meadow: left alone
        for _ in range(200):
            self.assertTrue(sheep.inside(poly, *farm.random_spot()))
        self.assertFalse(sheep.inside(poly, 1700, 640))  # the farmyard, behind the meadow


if __name__ == "__main__":
    unittest.main()

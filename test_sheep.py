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
        self.assertTrue(os.path.exists(sheep.WALLPAPER))


class Pasture(unittest.TestCase):
    def test_clamp_keeps_sheep_in_the_meadow(self):
        farm = sheep.Farm.__new__(sheep.Farm)  # just the geometry, no windows
        farm.screen, farm.area, farm.w, farm.h = (1920, 1080), (0, 0, 1920, 1040), 1920, 1040
        for x, y in ((-500, -500), (5000, 5000), (960, 0), (960, 900)):
            cx, cy = farm.clamp(x, y)
            self.assertTrue(60 <= cx <= 1860 and sheep.PASTURE_TOP * 1080 <= cy <= 1034, (cx, cy))


if __name__ == "__main__":
    unittest.main()

import unittest

from sheep import HOUR, complaint, consume, new_sheep, status, update_needs


def run(s, hours, step=60):
    for _ in range(int(hours * HOUR / step)):
        update_needs(s, step)


class Needs(unittest.TestCase):
    def test_water_runs_out_first(self):
        s = new_sheep()
        run(s, 4)
        self.assertEqual(s["water"], 0)
        self.assertGreater(s["food"], 0)
        self.assertEqual(complaint(s), "Thirsty!")

    def test_grazing_halves_food_drain(self):
        a, b = new_sheep(), new_sheep()
        update_needs(a, HOUR)
        update_needs(b, HOUR, grazing=True)
        self.assertAlmostEqual(100 - b["food"], (100 - a["food"]) / 2)

    def test_wool_grows_in_a_day(self):
        s = new_sheep()
        run(s, 24)
        self.assertAlmostEqual(s["wool"], 100)

    def test_neglect_makes_sick_then_leaves(self):
        s = new_sheep()
        run(s, 4)  # water just hit 0
        self.assertEqual(status(s), "ok")
        run(s, 4.1)
        self.assertEqual(status(s), "sick")
        run(s, 20)
        self.assertEqual(status(s), "leaving")

    def test_care_cures(self):
        s = new_sheep()
        run(s, 9)
        self.assertEqual(status(s), "sick")
        s["water"] = s["food"] = 80
        update_needs(s, 1)
        self.assertEqual(status(s), "ok")

    def test_consume_takes_from_stock(self):
        s = new_sheep()
        s["water"] = 10
        self.assertEqual(consume(s, "water", 30), 10)
        self.assertEqual(s["water"], 70)
        self.assertEqual(consume(s, "water", 10), 0)  # half a drink left
        self.assertEqual(s["water"], 100)  # 70 + 30, capped
        self.assertEqual(consume(s, "water", 0), 0)


if __name__ == "__main__":
    unittest.main()

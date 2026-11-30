import random
import unittest

import sheep as farm
from sheep import HOUR, LAMB_GROWS, MAX_SHEEP, catch_up, consume, fresh_state, hay_cost, migrate, new_sheep, status, \
    update_needs


def run(s, hours, step=60):
    for _ in range(int(hours * HOUR / step)):
        update_needs(s, step)


class Needs(unittest.TestCase):
    def test_water_runs_out_first(self):
        s = new_sheep()
        run(s, 4)
        self.assertEqual(s["water"], 0)
        self.assertGreater(s["food"], 0)

    def test_fleece_grows_in_six_hours_but_not_on_lambs(self):
        ewe, lamb = new_sheep(), new_sheep(age=0)
        update_needs(ewe, 6 * HOUR)
        update_needs(lamb, 6 * HOUR)
        self.assertAlmostEqual(ewe["wool"], 100)
        self.assertEqual(lamb["wool"], 0)

    def test_lamb_grows_up(self):
        s = new_sheep(age=0)
        self.assertTrue(farm.is_lamb(s))
        update_needs(s, LAMB_GROWS)
        self.assertFalse(farm.is_lamb(s))

    def test_neglect_makes_sick_then_leaves(self):
        s = new_sheep()
        run(s, 4 + 3.1)
        self.assertEqual(status(s), "sick")
        run(s, 9)
        self.assertEqual(status(s), "leaving")

    def test_consume_takes_from_stock(self):
        s = new_sheep()
        s["water"] = 10
        self.assertEqual(consume(s, "water", 30), 10)
        self.assertEqual(s["water"], 70)


class Farm(unittest.TestCase):
    def test_breeding_needs_a_ram_food_and_room(self):
        st = fresh_state()
        ewe = st["sheep"][0]
        self.assertGreater(farm.breed_chance(ewe, HOUR, st), 0)
        self.assertEqual(farm.breed_chance(st["sheep"][-1], HOUR, st), 0)  # the ram himself
        hungry = dict(ewe, food=30)
        self.assertEqual(farm.breed_chance(hungry, HOUR, st), 0)
        no_ram = dict(st, sheep=st["sheep"][:-1])
        self.assertEqual(farm.breed_chance(ewe, HOUR, no_ram), 0)
        full = dict(st, sheep=[new_sheep() for _ in range(MAX_SHEEP)] + [new_sheep("ram")])
        self.assertEqual(farm.breed_chance(ewe, HOUR, full), 0)

    def test_offline_is_gentle_and_capped(self):
        st = fresh_state()
        for s in st["sheep"]:
            s["water"], s["food"] = 90, 30
        catch_up(st, 100 * HOUR, random.Random(1))
        for s in st["sheep"][:5]:  # the original flock (newborn lambs start full)
            self.assertGreaterEqual(s["water"], 50)  # drained, but not below 50
            self.assertEqual(s["food"], 30)  # already low: left as it was, never lower
            self.assertEqual(s["neglect"], 0)
        adults = [s for s in st["sheep"] if not farm.is_lamb(s)]
        self.assertTrue(all(abs(s["wool"] - 100) < 1e-9 for s in adults))  # 8h cap > 6h fleece
        self.assertLessEqual(len(st["sheep"]), 5 + 4)  # at most one lamb per ewe

    def test_grazing_feeds_only_while_there_is_grass(self):
        fed, starved = new_sheep(), new_sheep()
        fed["food"] = starved["food"] = 50
        update_needs(fed, HOUR, grazing=True, grass=True)
        update_needs(starved, HOUR, grazing=True, grass=False)
        self.assertGreater(fed["food"], 50)
        self.assertLess(starved["food"], 50)

    def test_meadow_feeds_about_nine_grazers(self):
        self.assertEqual(farm.grass_after(50, 0, HOUR), 75)  # regrows on its own
        self.assertEqual(farm.grass_after(50, 100, HOUR), 0)  # a big flock strips it
        self.assertAlmostEqual(farm.GRASS_REGROW / farm.GRASS_EATEN, 5)  # break-even at 5 grazing at once,
        # which is about 9 sheep, since a sheep only grazes part of the time

    def test_selling_picks_ram_oldest_ewe_youngest_lamb(self):
        st = fresh_state()
        st["sheep"][2]["age"] += HOUR  # the oldest ewe
        st["sheep"] += [new_sheep(age=2 * HOUR), new_sheep(age=HOUR)]
        self.assertEqual(farm.sale_pick(st, "ram")["sex"], "ram")
        self.assertIs(farm.sale_pick(st, "ewe"), st["sheep"][2])
        self.assertEqual(farm.sale_pick(st, "lamb")["age"], HOUR)
        self.assertIsNone(farm.sale_pick(fresh_state(), "lamb"))

    def test_black_lambs_and_fleeces(self):
        rnd = random.Random(3)
        white_mum, black_mum = new_sheep(), new_sheep(black=True)
        whites = sum(farm.newborn(white_mum, rnd)["black"] for _ in range(2000))
        blacks = sum(farm.newborn(black_mum, rnd)["black"] for _ in range(2000))
        self.assertAlmostEqual(whites / 2000, farm.BLACK_CHANCE, delta=0.03)
        self.assertAlmostEqual(blacks / 2000, 0.5, delta=0.05)
        self.assertEqual(farm.fleece_price(black_mum), farm.BLACK_FLEECE_PRICE)
        self.assertEqual(farm.fleece_price({"sex": "ewe"}), farm.FLEECE_PRICE)  # old saves have no "black"

    def test_hay_costs_per_ten_units(self):
        self.assertEqual(hay_cost(200, 200), 0)
        self.assertEqual(hay_cost(0, 200), 20)
        self.assertEqual(hay_cost(195, 200), 1)

    def test_migrate_old_single_sheep_save(self):
        old = {"sheep": [{"x": 5, "y": 5, "water": 80, "food": 80, "wool": 70, "neglect": 0}],
               "trough": 40, "feeder": 100, "wool_total": 3, "original_wallpaper": "C:\\w.jpg"}
        st = migrate(old)
        self.assertEqual([s["sex"] for s in st["sheep"]], ["ewe", "ram"])
        self.assertEqual(st["sheep"][0]["wool"], 70)
        self.assertIsNone(st["sheep"][0]["x"])  # old window coordinates don't apply any more
        self.assertEqual(st["troughs"][0]["level"], 80)
        self.assertEqual((st["wool_total"], st["original_wallpaper"]), (3, "C:\\w.jpg"))
        self.assertIs(migrate(st), st)  # already new: untouched


if __name__ == "__main__":
    unittest.main()

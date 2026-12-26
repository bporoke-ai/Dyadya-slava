import math
import unittest

from story_paths import GAPS, INDOORS, POINTS, TASKS, TRACKS, PathFollower
from story_route import FIRST_SHOP_ROUTE, FIRST_SHOP_FOOT_ROUTE, CALL_GATE_INDEX
from story_styling import ROUTE


class Sim:
    def __init__(self, path):
        self.pos = POINTS[path][0]
        self.interior = int(path in INDOORS)
        self.sync = "vehicle" if TRACKS[path]["mode"] == "vehicle" else "onfoot"
        self.target = None
        self.moves = []
        self.exits = []

    def getallpickups(self):
        return {}

    def getbotsyncstate(self):
        return self.sync

    def getbotposition(self):
        return self.pos

    def getbotinterior(self):
        return self.interior

    def getbottargetposition(self):
        return self.target

    def MoveToCoord(self, *point, mode, completion_distance, stop_on_dialog):
        if self.target or not stop_on_dialog or (mode == "vehicle") != (self.sync == "vehicle"):
            raise AssertionError("incorrect or overlapping move")
        self.target = point
        self.radius = completion_distance
        self.moves.append(point)

    def setbotvehicle(self, vehicle):
        self.exits.append(vehicle)
        return True


def activate(key):
    follower = PathFollower()
    follower.quest("Ехать на заправку")
    if key == "ore":
        follower.quest("Переодеться в рабочую форму")
        follower.job_requested = True
        follower.hide()
    elif key.endswith("_return"):
        follower.quest("Сесть в автомобиль")
    else:
        follower.quest(next(task for task, paths in TASKS.items() if key in paths))
    return follower


class RecordedPaths(unittest.TestCase):
    def test_original_routes_are_unchanged(self):
        self.assertEqual(len(FIRST_SHOP_ROUTE), 26)
        self.assertEqual(FIRST_SHOP_ROUTE[-1], (2307.31, -1918.29, 21.04))
        self.assertEqual(CALL_GATE_INDEX, 21)
        self.assertEqual(FIRST_SHOP_FOOT_ROUTE[-1], (2310.625, -1911.559448, 22.008751))
        self.assertEqual(len(ROUTE), 32)
        self.assertEqual(ROUTE[0], (2307.605, -1917.152, 21.036))
        self.assertEqual(ROUTE[-1], (2313.583, -2607.240, 21.007))

    def test_no_recorded_motion_before_fuel_even_on_overlapping_paths(self):
        follower = PathFollower()
        api = Sim("farewell")
        for task in ("Подойти к дяде Славе", "Перекусить в уличном киоске",
                     "Вернуться к дяде Славе", "Подойти к парковке автомобилей",
                     "Сесть в “ласточку” дяди Славы", "Войти в магазин '24/7'",
                     "Купить аптечку", "Выйти из магазина", "Сесть в автомобиль",
                     "Отправиться в Стайлинг-центр"):
            follower.quest(task)
            self.assertFalse(follower.options, task)
            self.assertIsNone(follower.tick(api, False, False, 0), task)
        self.assertFalse(api.moves)
        follower.quest("Ехать на заправку")
        follower.hide()
        follower.quest("Войти в магазин '24/7'")
        self.assertEqual(follower.options, ("second_door",))
        follower.quest("Сесть в автомобиль")
        self.assertEqual(follower.options, ("second_return", "mine_return"))
        follower.quest("Вернуться к дяде Славе")
        self.assertIn("farewell", follower.options)
        follower.quest("Подойти к дяде Славе")
        follower.quest("Вернуться к дяде Славе")
        self.assertFalse(follower.options)

    def test_geometry_and_sources(self):
        self.assertEqual(len(TRACKS), 20)
        self.assertEqual(sum(map(len, POINTS.values())), 395)
        end = 0
        for key, path in POINTS.items():
            track = TRACKS[key]
            start, stop = track["seconds"]
            self.assertTrue(end <= start < stop, key)
            end = stop
            self.assertGreaterEqual(track["samples"], len(path))
            self.assertGreater(len(path), 1)
            for a, b in zip(path, path[1:]):
                self.assertEqual(len(a), 3)
                self.assertTrue(0 < math.dist(a,b) <= (27.02 if track["mode"] == "vehicle" else 5.02), key)
                self.assertLess(abs(a[2]-b[2]), 4)

    def test_each_recorded_leg_in_order_with_motion_confirmation(self):
        for key, path in POINTS.items():
            with self.subTest(path=key):
                follower, api = activate(key), Sim(key)
                for i in range(len(path)+1):
                    result = follower.tick(api, False, False, i)
                    if result != "route_dispatched":
                        break
                    self.assertEqual(follower.key, key)
                    self.assertEqual(follower.tick(api, False, False, i), "route_moving")
                    api.pos, api.target = api.target, None
                expected = "route_wait_offer" if key in GAPS else "route_wait_park" if key == "home_park" else None
                if key == "fuel":
                    expected = "route_wait_fuel_task"
                elif key in ("pull_out", "arzamas"):
                    expected = "route_wait_slava_call"
                self.assertEqual(result, expected)
                self.assertTrue(api.moves)
                self.assertLessEqual(math.dist(api.pos,path[-1]), 4 if key == "home_park" else 0.65)
                indices = [path.index(p) for p in api.moves]
                self.assertEqual(indices, sorted(set(indices)))

    def test_no_interpolation_through_unobserved_world_changes(self):
        for key, after in GAPS.items():
            follower, api = activate(key), Sim(key)
            api.pos = POINTS[key][-1]
            self.assertEqual(follower.tick(api, False, False, 0), "route_wait_offer")
            api.pos = (0, 0, 0)
            self.assertEqual(follower.tick(api, False, False, 1), "route_wait_offer")
            api.pos, api.sync = POINTS[after][0], "onfoot"
            self.assertEqual(follower.tick(api, False, False, 2), "route_wait_offer")
            self.assertFalse(api.moves)
            api.sync = "vehicle"
            self.assertEqual(follower.tick(api, False, False, 3), "route_dispatched")
            self.assertEqual(api.target, POINTS[after][1])

    def test_station_exit_does_not_start_walk_until_purchase_task(self):
        follower, api = activate("pull_out"), Sim("pull_out")
        api.pos = POINTS["pull_out"][-1]
        follower.hide()
        follower.prepare_station_exit()
        self.assertEqual(follower.tick(api, False, False, 0), "route_wait_park")
        follower.prepare_station_exit()
        self.assertEqual(follower.tick(api, False, False, 1), "route_wait_exit")
        api.sync, api.pos = "onfoot", POINTS["canister"][0]
        for now in range(2, 22):
            self.assertIsNone(follower.tick(api, False, False, now))
            self.assertIsNone(follower.progress())
            self.assertEqual(api.moves, [])
        follower.quest("Купить канистру с бензином")
        self.assertEqual(follower.tick(api, False, False, 22), "route_dispatched")
        progress = follower.progress()
        follower.quest("Купить канистру с бензином")
        self.assertEqual(follower.progress(), progress)
        self.assertEqual(follower.tick(api, False, False, 23), "route_moving")
        self.assertEqual(len(api.moves), 1)
        self.assertEqual(api.exits, [0])

    def test_purchase_task_does_not_repeat_pending_station_exit(self):
        follower, api = activate("pull_out"), Sim("pull_out")
        api.pos = POINTS["pull_out"][-1]
        follower.prepare_station_exit()
        self.assertFalse(follower.options)
        self.assertEqual(follower.tick(api, False, False, 0), "route_wait_park")
        self.assertEqual(follower.tick(api, False, False, 1), "route_wait_exit")
        follower.quest("Купить канистру с бензином")
        for now in (2, 4):
            self.assertEqual(follower.tick(api, False, False, now), "route_wait_exit")
        self.assertEqual(api.exits, [0])
        self.assertFalse(api.moves)

    def test_stop_then_exit_then_walk_without_repeated_exit(self):
        for key, parked, foot in (("canister","pull_out","canister"),
                                   ("mine_door","mine_park","mine_door"),
                                   ("home_park","home_park","farewell")):
            follower, api = activate(key), Sim(parked)
            api.pos = POINTS[parked][-1]
            self.assertEqual(follower.tick(api, False, False, 0), "route_wait_park")
            self.assertEqual(follower.tick(api, False, False, 1), "route_wait_exit")
            self.assertEqual(follower.tick(api, False, False, 2), "route_wait_exit")
            self.assertEqual(api.exits, [0])
            api.sync, api.pos = "onfoot", POINTS[foot][0]
            self.assertEqual(follower.tick(api, False, False, 3), "route_dispatched")
            self.assertEqual(follower.key, foot)

    def test_stale_unknown_or_incompatible_state(self):
        follower, api = activate("belt"), Sim("belt")
        for frozen, busy in ((None,False),(True,False),(False,True)):
            self.assertIsNone(follower.tick(api, frozen, busy, 0))
        api.interior = 0
        self.assertIsNone(follower.tick(api, False, False, 0))
        api.interior, api.pos = 1, (math.nan,0,0)
        self.assertIsNone(follower.tick(api, False, False, 0))
        api.pos = POINTS["belt"][0]
        follower.quest("Задание изменилось")
        self.assertIsNone(follower.tick(api, False, False, 0))
        self.assertFalse(api.moves)

    def test_duplicate_task_and_interrupted_move(self):
        follower, api = activate("fuel"), Sim("fuel")
        self.assertEqual(follower.tick(api, False, False, 0), "route_dispatched")
        follower.quest("Ехать на заправку")
        self.assertEqual(follower.tick(api, False, False, 1), "route_moving")
        api.target = None
        self.assertEqual(follower.tick(api, False, False, 2), "route_failed")
        self.assertEqual(follower.tick(api, False, False, 3), "route_failed")
        self.assertEqual(len(api.moves), 1)

    def test_resume_in_middle_of_drive(self):
        follower, api = activate("fuel"), Sim("fuel")
        path = POINTS["fuel"]
        api.pos = tuple((x+y)/2 for x,y in zip(path[12],path[13]))
        self.assertEqual(follower.tick(api, False, False, 0), "route_dispatched")
        self.assertEqual(api.target, path[13])

    def test_no_mining_approach_without_job_request(self):
        follower, api = activate("locker"), Sim("ore")
        follower.hide()
        self.assertIsNone(follower.tick(api, False, False, 1))
        self.assertFalse(api.moves)


class FuelTrip(unittest.TestCase):
    marker = dict(type=85, style=0, position=(2241.5676, -1783.5953, 21.7563))

    def test_from_original_styling_stop_to_live_pump(self):
        follower, api = activate("fuel"), Sim("fuel")
        api.pos = ROUTE[-1]
        path = POINTS["fuel"]
        expected = (*path[:-1], (*self.marker["position"][:2], path[-1][2]))
        for point, destination in enumerate(expected, 1):
            self.assertEqual(follower.tick(api, False, False, point, icons={0: self.marker}), "route_dispatched")
            self.assertEqual(api.target, destination)
            self.assertEqual(follower.progress(), dict(path="fuel", point=point, total=77, reached=False))
            self.assertEqual(follower.tick(api, False, False, point), "route_moving")
            api.pos, api.target = api.target, None
        self.assertLess(api.radius, 0.45)
        for t in (78, 79):
            self.assertEqual(follower.tick(api, False, False, t, icons={}), "route_wait_fuel_task")
            self.assertTrue(follower.progress()["reached"])
        self.assertEqual(len(api.moves), 77)
        follower.quest("Заправить автомобиль")
        self.assertIsNone(follower.progress())
        self.assertIsNone(follower.tick(api, False, False, 80))
        follower.quest("Отъехать от заправки")
        self.assertEqual(follower.tick(api, False, False, 81), "route_dispatched")
        self.assertEqual(api.target, POINTS["pull_out"][1])

    def test_connector_is_limited_to_outdoor_driver_at_garage(self):
        follower, api = activate("fuel"), Sim("fuel")
        api.pos = ROUTE[-1]
        for frozen, busy in ((True, False), (None, False), (False, True)):
            self.assertIsNone(follower.tick(api, frozen, busy, 1))
        api.interior = 1
        self.assertIsNone(follower.tick(api, False, False, 2))
        api.sync, api.interior = "onfoot", 0
        self.assertIsNone(follower.tick(api, False, False, 3))
        api.sync = "vehicle"
        api.pos = (ROUTE[-1][0], ROUTE[-1][1] + 8, ROUTE[-1][2])
        self.assertIsNone(follower.tick(api, False, False, 4))
        self.assertFalse(api.moves)

    def test_wrong_ambiguous_or_missing_icons_keep_recorded_pump(self):
        for icons in ({}, {0: self.marker, 1: self.marker}, {0: dict(self.marker, style=1)},
                      {0: dict(self.marker, position=ROUTE[-1])}, {0: dict(self.marker, type=1)},
                      {0: dict(self.marker, position=(math.nan, 0, 0))}):
            follower, api = activate("fuel"), Sim("fuel")
            api.pos = POINTS["fuel"][-2]
            self.assertEqual(follower.tick(api, False, False, 0, icons=icons), "route_dispatched")
            self.assertEqual(api.target, POINTS["fuel"][-1])

    def test_last_meter_is_not_skipped(self):
        follower, api = activate("fuel"), Sim("fuel")
        self.assertEqual(follower.tick(api, False, False, 1, icons={0:self.marker}), "route_dispatched")
        self.assertEqual(api.target, POINTS["fuel"][1])
        follower, api = activate("fuel"), Sim("fuel")
        api.pos = POINTS["fuel"][-1]
        self.assertEqual(follower.tick(api, False, False, 0, icons={0:self.marker}), "route_dispatched")
        self.assertEqual(api.target, (2241.5676, -1783.5953, 20.94))


class RideSkip(unittest.TestCase):
    OFFER = dict(o=1, t=7, s=12, b=0, d=10, i="Хочешь пропустить поездку?", k="Да")

    def setup_ride(self, key):
        from unittest.mock import Mock
        follower, api = activate(key), Sim(key)
        api.pos = POINTS[key][-3]
        api.is_connected = lambda: True
        api.send_notification_response = Mock()
        api.StopMoveToCoord = Mock(side_effect=lambda **kw: setattr(api, "target", None))
        self.assertEqual(follower.tick(api, False, False, 0), "route_dispatched")
        return follower, api

    def test_skip_once_and_wait_for_driver_at_new_position(self):
        for key, after in GAPS.items():
            f, api = self.setup_ride(key)
            f.notification(self.OFFER, 1)
            self.assertEqual(f.tick(api, False, False, 1.2), "route_skip_requested")
            api.StopMoveToCoord.assert_called_once()
            self.assertIsNone(api.target)
            f.notification(self.OFFER, 2)
            f.hide()
            self.assertEqual(f.tick(api, False, False, 3), "route_wait_transfer")
            api.pos = POINTS[after][0]
            api.sync = "onfoot"
            self.assertEqual(f.tick(api, False, False, 4), "route_wait_transfer")
            api.sync = "vehicle"
            self.assertEqual(f.tick(api, True, False, 5), "route_wait_transfer")
            self.assertEqual(len(api.moves), 1)
            self.assertEqual(f.tick(api, False, False, 6), "route_dispatched")
            self.assertEqual(api.target, POINTS[after][1])
            api.send_notification_response.assert_called_once_with(notification_type=7, notification_s=12, button=0)

    def test_notification_close_expiry_unexpected_button_or_price(self):
        for change in ({"k":"Нет"}, {"o":0}, {"s":False}, {"price":1},
                       {"b":-1}, {"i":"Другой вопрос?"}, {"d":0}):
            f, api = self.setup_ride("mine_road")
            f.notification(dict(self.OFFER, **change), 1)
            f.tick(api,False,False,2)
            api.send_notification_response.assert_not_called()
        for close in (True, False):
            f, api = self.setup_ride("home_road")
            f.notification(self.OFFER, 1)
            if close:
                f.notification({"c": 1}, 2)
            f.tick(api, False, False, 3 if close else 11)
            api.send_notification_response.assert_not_called()

    def test_missing_transfer_and_new_task(self):
        f, api = self.setup_ride("mine_road")
        f.notification(self.OFFER, 0)
        self.assertEqual(f.tick(api, False, False, 1), "route_skip_requested")
        self.assertEqual(f.tick(api, True, False, 16), "route_transfer_timeout")
        self.assertEqual(len(api.moves), 1)
        f.quest("Войти в шахту")
        self.assertIsNone(f.tick(api,False,False,17))
        api.send_notification_response.assert_called_once()

    def test_do_not_skip_away_from_segment_or_on_other_quest(self):
        for key in ("fuel", "mine_road"):
            f, api = self.setup_ride(key)
            if key == "mine_road":
                api.pos = POINTS[key][0]
            f.notification(self.OFFER, 0)
            f.tick(api,False,False,1)
            api.send_notification_response.assert_not_called()
            api.StopMoveToCoord.assert_not_called()

    def test_both_recorded_offer_locations_stop_before_answer_and_resume(self):
        from unittest.mock import Mock
        locations = {"mine_road": (2752.92, -1251.14, 32.78),
                     "home_road": (2715.13, 1899.55, 15.18)}
        for key, pos in locations.items():
            f, api = activate(key), Sim(key)
            api.is_connected = lambda: True
            api.StopMoveToCoord = Mock(return_value=True)  # asynchronous stop
            api.send_notification_response = Mock()
            api.pos = pos
            self.assertEqual(f.tick(api, False, False, 0), "route_dispatched")
            f.notification(dict(self.OFFER, t=5, s=71), 1)
            for now in (1, 1.1):
                self.assertEqual(f.tick(api, False, False, now), "route_stopping")
                api.send_notification_response.assert_not_called()
            api.StopMoveToCoord.assert_called_once()
            api.target = None
            self.assertEqual(f.tick(api, False, False, 1.3), "route_skip_requested")
            api.send_notification_response.assert_called_once_with(notification_type=5, notification_s=71, button=0)
            api.sync = "none"
            self.assertEqual(f.tick(api, False, False, 2), "route_wait_transfer")
            api.sync = "vehicle"
            api.pos = POINTS[GAPS[key]][0]
            self.assertEqual(f.tick(api, False, False, 4), "route_dispatched")
            self.assertEqual(f.progress()["path"], GAPS[key])
            self.assertEqual(api.target, POINTS[GAPS[key]][1])

    def test_no_answer_on_stop_failure_closed_offer_or_unrelated_motion(self):
        for case in ("failed", "closed", "unrelated"):
            f, api = self.setup_ride("home_road")
            api.StopMoveToCoord.side_effect = None
            api.StopMoveToCoord.return_value = case != "failed"
            if case == "unrelated":
                api.target = (0, 0, 0)
            f.notification(self.OFFER, 1)
            state = f.tick(api, False, False, 2)
            if case == "failed":
                self.assertEqual(state, "route_failed")
            elif case == "closed":
                self.assertEqual(state, "route_stopping")
                f.notification({"c": 1}, 2.1)
                api.target = None
                self.assertEqual(f.tick(api, False, False, 3), "route_wait_offer")
            else:
                api.StopMoveToCoord.assert_not_called()
            api.send_notification_response.assert_not_called()
            self.assertEqual(len(api.moves), 1)

    def test_no_offer_means_no_skip_even_at_last_point(self):
        for key in GAPS:
            f, api = activate(key), Sim(key)
            api.pos = POINTS[key][-1]
            for t in (1, 2, 4):
                self.assertEqual(f.tick(api, False, False, t), "route_wait_offer")
                self.assertIsNone(f.requested_at)
                self.assertFalse(api.moves)


class RouteCounterTests(unittest.TestCase):
    def test_early_and_late_controllers_count_from_one(self):
        from story_route import FirstShopDrive
        from story_styling import StylingDrive
        from story_paths import active_progress, progress_text
        first, styling, follower = FirstShopDrive(), StylingDrive(), PathFollower()
        def label():
            return progress_text(active_progress(follower, first, styling))
        self.assertEqual(label(), "")
        first.index = 0
        self.assertIn("1/26", label())
        first.index = 25
        self.assertIn("26/26", label())
        first.reset()
        styling.active, styling.index = True, 0
        self.assertIn("1/32", label())
        styling.reset()
        for key in TRACKS:
            follower = activate(key)
            api = Sim(key)
            api.pos = POINTS[key][0]
            self.assertEqual(follower.tick(api, False, False, 1), "route_dispatched", key)
            self.assertIn(f"{POINTS[key].index(api.target)+1}/{len(POINTS[key])}", label(), key)

    def test_live_mine_goals_refine_only_the_last_leg(self):
        for key in ("ore", "mine_door", "belt", "foreman", "farewell"):
            f, api = activate(key), Sim(key)
            x, y, z = POINTS[key][-1]
            api.pos = (x, y, z)
            icon = dict(type=85, style=0, position=(x+1, y, z))
            self.assertEqual(f.tick(api, False, False, 0, icons={0:icon}), "route_dispatched", key)
            self.assertEqual(api.target, icon["position"])
            api.pos, api.target = api.target, None
            self.assertIsNone(f.tick(api, False, False, 1, icons={}))
            self.assertTrue(f.progress()["reached"])

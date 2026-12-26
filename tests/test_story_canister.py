"""Offline station handoff. The canister is not at the last sampled footprint."""
import math
import unittest
from unittest.mock import Mock

from story_paths import POINTS, PathFollower
from story_work import CANISTER, TutorialWork


PUMP = (2241.567626953125, -1783.5953369140625, 21.756336212158203)
OLD_STOP = (2242.37, -1783.58, 21.76)
WINDOW_POS = (2241.37769, -1783.48535, 21.75626)
GPS = {0: dict(type=85, style=0, position=PUMP)}
WINDOW = dict(dialog_id=0, dialog_style=0, dialog_title="{FFCD00}Покупка канистры",
              dialog_info="{FFFFFF}Канистра на этой заправке стоит 500 руб\nВы хотите купить ее?",
              dialog_button1="Да", dialog_button2="Нет")
END = POINTS["canister"][-1]
ROW = dict(model_id=1650, spawn_type=23, x=PUMP[0], y=PUMP[1], z=PUMP[2])


class StationHandoff(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.getbotsyncstate.return_value = "onfoot"
        self.api.getbotinterior.return_value = 0
        self.api.getbottargetposition.return_value = None
        self.api.getbotposition.return_value = POINTS["canister"][-2]
        self.api.getallpickups.return_value = {91: ROW}
        self.api.is_connected.return_value = True
        self.api.SendPickup.return_value = None
        self.path = PathFollower()
        self.path.quest(CANISTER)
        self.work = TutorialWork()
        self.work.quest(CANISTER, station_call_complete=True)

    def arrive(self):
        self.api.getbotposition.return_value = self.api.MoveToCoord.call_args.args
        self.api.getbottargetposition.return_value = None

    def test_present_pickup_refines_only_the_last_waypoint(self):
        self.assertGreater(math.dist(PUMP, OLD_STOP), .5)
        self.assertLess(math.dist(PUMP, END), .001)
        self.assertEqual(self.path.tick(self.api, False, False, 1), "route_dispatched")
        self.assertEqual(self.api.MoveToCoord.call_args.args, PUMP)
        self.assertLess(self.api.MoveToCoord.call_args.kwargs["completion_distance"], .5)
        self.assertEqual(self.path.progress()["point"], 14)
        self.arrive()
        self.assertIsNone(self.path.tick(self.api, False, False, 2))
        self.assertTrue(self.path.progress()["reached"])

    def test_late_spawn_gets_one_short_approach_with_same_waypoint_number(self):
        self.api.getallpickups.return_value = {}
        self.assertEqual(self.path.tick(self.api, False, False, 1), "route_dispatched")
        self.assertEqual(self.api.MoveToCoord.call_args.args, END)
        self.arrive()
        self.assertIsNone(self.path.tick(self.api, False, False, 2))
        shifted = (PUMP[0] - .8, *PUMP[1:])
        self.api.getallpickups.return_value = {91: dict(ROW, x=shifted[0])}
        self.assertEqual(self.path.tick(self.api, False, False, 3), "route_dispatched")
        self.assertEqual(self.path.progress(), dict(path="canister", point=14, total=14, reached=False))
        self.assertEqual(self.api.MoveToCoord.call_args.args, shifted)
        self.api.getbottargetposition.return_value = shifted
        self.assertEqual(self.path.tick(self.api, False, False, 4), "route_moving")
        self.arrive()
        for now in (5, 6, 7):
            self.assertIsNone(self.path.tick(self.api, False, False, now))
        self.assertEqual(self.api.MoveToCoord.call_count, 2)
        self.assertTrue(self.path.progress()["reached"])

    def test_no_contact_from_old_end_position(self):
        self.api.getbotposition.return_value = OLD_STOP
        for now in (1, 2):
            self.assertEqual(self.contact(now), "canister_wait_contact")
        self.api.SendPickup.assert_not_called()

    def test_wrong_ambiguous_or_distant_pickups_do_not_steer_walk(self):
        self.api.getbotposition.return_value = END
        for rows in ({91: ROW, 92: dict(ROW, x=END[0])}, {91: dict(ROW, model_id=19132)},
                     {91: dict(ROW, spawn_type=0)}, {91: dict(ROW, x=END[0] + 2.1)},
                     {91: dict(ROW, z=float("nan"))}, {"91": ROW}):
            self.api.getallpickups.return_value = rows
            self.assertIsNone(self.path.tick(self.api, False, False, 1))
            self.work.pickup_tick(self.api, "canister", False)
        self.api.MoveToCoord.assert_not_called()
        self.api.SendPickup.assert_not_called()

    def contact(self, now, frozen=False):
        return self.work.pickup_tick(self.api, "canister", frozen, now=now)

    def test_wait_for_same_live_object_when_contact_is_interrupted(self):
        self.api.getbotposition.return_value = PUMP
        self.assertEqual(self.contact(1), "canister_wait_contact")
        self.assertIsNone(self.contact(1.2, frozen=True))
        self.assertEqual(self.contact(1.3), "canister_wait_contact")
        self.api.getallpickups.return_value = {92: ROW}
        self.assertEqual(self.contact(1.6), "canister_wait_contact")
        self.api.getbottargetposition.return_value = END
        self.assertIsNone(self.contact(1.9))
        self.api.getbottargetposition.return_value = None
        self.assertEqual(self.contact(2.0), "canister_wait_contact")
        self.assertEqual(self.contact(2.24), "canister_wait_contact")
        self.api.SendPickup.assert_not_called()
        self.assertEqual(self.contact(2.25), "story_pickup_sent")
        self.api.SendPickup.assert_called_once_with(92)

    def test_lost_pickup_never_turns_into_a_request(self):
        self.api.getbotposition.return_value = PUMP
        self.assertEqual(self.contact(1), "canister_wait_contact")
        self.api.getallpickups.return_value = {}
        self.assertEqual(self.contact(2), "story_wait_pickup")
        self.assertNotIn("canister_distance_cm", self.work.report)
        self.assertEqual(self.work.report["canister_candidates"], 0)
        self.assertEqual(self.contact(13), "canister_pickup_timeout")
        self.api.getallpickups.return_value = {91: ROW}
        self.assertEqual(self.contact(14), "canister_pickup_timeout")
        self.api.SendPickup.assert_not_called()

    def test_no_window_times_out_once_without_resending_or_claiming_success(self):
        self.api.getbotposition.return_value = (PUMP[0] - .4, *PUMP[1:])
        self.assertEqual(self.contact(0), "canister_wait_contact")
        for now in (.25, 1, 5, 12):
            self.assertEqual(self.contact(now), "story_pickup_sent")
        self.assertEqual(self.contact(12.25), "canister_dialog_timeout")
        self.assertEqual(self.work.report, dict(canister_candidates=1, canister_distance_cm=40,
                                                canister_pickup_sent=True))
        self.api.SendPickup.assert_called_once_with(91)
        self.api.SendDialogResponse.assert_not_called()
        self.work.quest("Подойти к дяде Славе")
        self.assertIsNone(self.work.canister_timeout(30))

    def test_hidden_hud_needs_the_requested_pickup_and_a_fresh_valid_window(self):
        self.api.getbotposition.return_value = PUMP
        dialog = dict(dialog_id=0, dialog_style=0, dialog_title="Покупка канистры",
                      dialog_info="Канистра на этой заправке стоит 500 руб\nВы хотите купить ее?",
                      dialog_button1="Да", dialog_button2="Нет")
        self.assertEqual(self.contact(0), "canister_wait_contact")
        self.assertEqual(self.contact(.25), "story_pickup_sent")
        self.assertIsNone(self.work.dialog_action(self.api, None, dialog, None, CANISTER))
        self.work.shown(*dialog.values())
        self.assertTrue(self.work.report["canister_dialog_seen"])
        self.assertIsNone(self.work.dialog_action(self.api, None, dialog, None, ""))
        self.assertEqual(self.work.dialog_action(self.api, None, dialog, None, CANISTER).kind, "fuel_canister")
        self.work.canister_requested(1000, 1)
        self.assertIsNone(self.work.dialog_action(self.api, None, dialog, None, CANISTER))
        self.assertIsNone(self.work.canister_timeout(12.99))
        self.assertEqual(self.work.canister_timeout(13), "canister_purchase_timeout")
        self.assertNotIn("canister_next_task", self.work.report)

    def test_mismatched_dialog_reported_separately_from_missing_window(self):
        self.api.getbotposition.return_value = PUMP
        self.assertEqual(self.contact(1), "canister_wait_contact")
        self.assertEqual(self.contact(1.3), "story_pickup_sent")
        self.work.shown(0, 0, "Покупка канистры", "Другое предложение", "Да", "Нет")
        self.assertIsNone(self.work.dialog_action(self.api, CANISTER, self.work.dialog, None, CANISTER))
        self.assertNotIn("canister_dialog_seen", self.work.report)
        self.assertEqual(self.work.canister_timeout(14), "canister_dialog_blocked")
        self.api.SendDialogResponse.assert_not_called()

    def test_spawn_just_before_deadline_allows_approach_and_settling(self):
        self.api.getbotposition.return_value = END
        self.api.getallpickups.return_value = {}
        self.assertEqual(self.contact(0), "story_wait_pickup")
        self.api.getallpickups.return_value = {91: ROW}
        self.work.canister_target_found(11.9)
        self.api.getbotposition.return_value = PUMP
        self.assertEqual(self.contact(12.5), "canister_wait_contact")
        self.assertEqual(self.contact(12.8), "story_pickup_sent")
        self.work.canister_target_found(23)
        self.assertEqual(self.work.canister_timeout(25), "canister_dialog_timeout")
        self.api.SendPickup.assert_called_once_with(91)

    def test_only_the_purchase_task_after_the_call_can_use_gps(self):
        work = TutorialWork()
        work.quest("Отъехать от заправки")
        self.assertIsNone(work.canister_route_state(GPS, 1))
        self.assertIsNone(work.canister_gps)
        work.quest(CANISTER)
        self.assertEqual(work.canister_route_state(GPS, 2), "story_missing_station_call")
        self.assertIsNone(work.canister_gps)
        for icons in ({}, {0: dict(GPS[0], position=POINTS["pull_out"][-1])},
                      {0: dict(GPS[0], type=1)}, {0: dict(GPS[0], style=1)},
                      {0: GPS[0], 1: GPS[0]}):
            self.assertEqual(self.work.canister_route_state(icons, 5), "canister_wait_gps")
        self.assertEqual(self.work.canister_timeout(17), "canister_gps_timeout")
        self.api.MoveToCoord.assert_not_called()

    def test_gps_selects_final_point_before_pickup_streams_in(self):
        self.api.getallpickups.return_value = {}
        self.assertEqual(self.work.canister_route_state({}, 1), "canister_wait_gps")
        target = (PUMP[0] - .75, *PUMP[1:])
        self.assertIsNone(self.work.canister_route_state({0: dict(GPS[0], position=target)}, 3))
        self.assertIsNone(self.work.canister_timeout(15))
        self.assertEqual(self.path.tick(self.api, False, False, 15, canister_gps=self.work.canister_gps),
                         "route_dispatched")
        self.assertEqual(self.api.MoveToCoord.call_args.args, target)
        self.assertEqual(self.api.MoveToCoord.call_args.kwargs["completion_distance"], .25)
        self.assertEqual(self.path.progress()["point"], 14)
        self.arrive()
        self.assertIsNone(self.path.tick(self.api, False, False, 16, canister_gps=self.work.canister_gps))
        self.assertEqual(self.contact(16), "story_wait_pickup")
        # A late object should still get one short correction from the GPS
        # endpoint and enough time for a stationary contact at the new point.
        self.api.getallpickups.return_value = {91: ROW}
        self.assertEqual(self.path.tick(self.api, False, False, 27.9, canister_gps=self.work.canister_gps),
                         "route_dispatched")
        self.assertEqual(self.api.MoveToCoord.call_args.args, PUMP)
        self.assertEqual(self.path.canister_object, PUMP)
        self.work.canister_target_found(27.9)
        self.arrive()
        self.assertIsNone(self.path.tick(self.api, False, False, 29, canister_gps=self.work.canister_gps))
        self.assertEqual(self.contact(29), "canister_wait_contact")
        self.assertEqual(self.contact(29.3), "story_pickup_sent")
        self.api.SendPickup.assert_called_once_with(91)

    def test_interrupted_walk_can_resume_once_and_has_a_deadline(self):
        self.work.canister_route_state(GPS, 1)
        self.api.getbotposition.return_value = POINTS["canister"][0]
        self.assertEqual(self.path.tick(self.api, False, False, 1), "route_dispatched")
        target = self.api.MoveToCoord.call_args.args
        self.path.empty_dialog()
        self.assertEqual(self.path.tick(self.api, False, False, 2), "route_dispatched")
        self.assertEqual(self.api.MoveToCoord.call_args.args, target)
        self.path.empty_dialog()
        self.assertEqual(self.path.tick(self.api, False, False, 3), "route_failed")
        self.assertIsNone(self.work.canister_timeout(45.9))
        self.assertEqual(self.work.canister_timeout(46), "canister_walk_timeout")

    def test_approach_dialog_without_manual_pickup_can_be_answered_once(self):
        self.assertIsNone(self.work.canister_route_state(GPS, 1))
        self.api.getbotposition.return_value = WINDOW_POS
        self.api.getbottargetposition.return_value = PUMP
        self.work.shown(*WINDOW.values(), api=self.api)
        self.assertIsNone(self.work.dialog_action(self.api, CANISTER, WINDOW, None, CANISTER))
        self.api.getbottargetposition.return_value = None
        self.assertEqual(self.work.report["canister_distance_cm"], 22)
        self.assertEqual(self.work.report["canister_price"], 500)
        self.assertTrue(self.work.report["canister_dialog_seen"])
        self.assertIsNone(self.contact(2))
        self.api.SendPickup.assert_not_called()
        self.api.getbotposition.return_value = OLD_STOP
        self.assertEqual(self.work.dialog_action(self.api, CANISTER, WINDOW, None, CANISTER).kind,
                         "fuel_canister")
        self.work.canister_requested(1000, 3)
        self.work.shown(*WINDOW.values(), api=self.api)
        self.assertIsNone(self.work.dialog_action(self.api, CANISTER, WINDOW, None, CANISTER))
        self.assertEqual(self.work.canister_route_state(GPS, 4), "canister_wait_purchase")
        self.assertNotIn("canister_next_task", self.work.report)
        self.work.quest("Войти в магазин '24/7'")
        self.assertTrue(self.work.report["canister_next_task"])
        self.assertIsNone(self.work.canister_timeout(30))
        self.assertIsNone(self.work.canister_gps)

    def test_unrelated_windows_do_not_become_valid_on_approach(self):
        self.work.canister_route_state(GPS, 1)
        for pos, sync, interior, dialog in (
                (POINTS["pull_out"][-1], "onfoot", 0, WINDOW),
                (PUMP, "vehicle", 0, WINDOW), (PUMP, "onfoot", 1, WINDOW),
                (PUMP, "onfoot", 0, dict(WINDOW, dialog_button1="Нет")),
                (PUMP, "onfoot", 0, dict(WINDOW, dialog_info=WINDOW["dialog_info"].replace("500", "501")))):
            self.api.getbotposition.return_value = pos
            self.api.getbotsyncstate.return_value = sync
            self.api.getbotinterior.return_value = interior
            self.work.shown(*dialog.values(), api=self.api)
            self.api.getbotposition.return_value = PUMP
            self.api.getbotsyncstate.return_value = "onfoot"
            self.api.getbotinterior.return_value = 0
            self.assertIsNone(self.work.dialog_action(self.api, CANISTER, dialog, None, CANISTER))
        self.work.quest("Войти в магазин '24/7'")
        self.assertNotIn("canister_next_task", self.work.report)

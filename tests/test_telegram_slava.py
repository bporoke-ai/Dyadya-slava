import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import main


class TelegramSlavaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.chat = SimpleNamespace(type="private", send_document=AsyncMock())
        self.update = SimpleNamespace(effective_user=SimpleNamespace(id=1), effective_chat=self.chat,
                                      callback_query=SimpleNamespace(data="test:slava", answer=AsyncMock()))
        self.context = SimpleNamespace(bot_data={}, user_data={})

    async def test_existing_button_runs_one_test_and_reports_failure(self):
        host, port = main.EXAMPLE_SERVER
        process = Mock()
        process.poll.return_value = None
        failed = dict(tutorial_task="Сесть в автомобиль", tutorial="car_entry_failed",
                      engine_log=["PRIVATE"], character=dict(sync="onfoot", dialog="PRIVATE"),
                      test_timeline=[dict(event="car_entry", vehicle_id=7, dispatched=False,
                                          payload="PRIVATE")])
        with (
            patch.dict(os.environ, {"BOT_OWNER_ID": "1", "BOT_TUTORIAL_TEST_ENDPOINT": f"{host}:{port}"}),
            patch.object(main, "show_screen", new_callable=AsyncMock),
            patch.object(main, "resource_snapshot", return_value=None),
            patch.object(main.rakbot, "random_nick", return_value="Test_User"),
            patch.object(main.rakbot, "launch", return_value=(process, None)) as launch,
            patch.object(main, "read_status", side_effect=[failed, failed, {}]),
            patch.object(main, "stop_process", new_callable=AsyncMock) as stop,
        ):
            await main.button_callback(self.update, self.context)
            await self.context.bot_data["launch_task"]
        launch.assert_called_once_with(host, port, "Test_User", "auto", None, None, True,
                                       tutorial_test=True, auto_upgrade=False)
        stop.assert_awaited_once()
        self.chat.send_document.assert_awaited_once()
        output = self.chat.send_document.await_args.kwargs
        self.assertIn("Сесть в автомобиль", output["caption"])
        report = json.load(output["document"])
        self.assertNotIn("PRIVATE", str(report))
        self.assertNotIn("Test_User", str(report))
        self.assertEqual(report["last_stage"], "car_entry_failed")
        self.assertEqual(report["result"], "car_entry_failed")
        self.assertFalse(report["reward_verified"])
        self.assertEqual(report["snapshots"][0]["status"]["test_timeline"][0]["vehicle_id"], 7)

    async def test_no_endpoint_no_launch(self):
        with (
            patch.dict(os.environ, {"BOT_OWNER_ID": "1", "BOT_TUTORIAL_TEST_ENDPOINT": ""}),
            patch.object(main, "show_screen", new_callable=AsyncMock) as show,
            patch.object(main.rakbot, "launch") as launch,
        ):
            await main.button_callback(self.update, self.context)
            launch.assert_not_called()
            self.assertNotIn("launch_task", self.context.bot_data)
            self.assertIn("BOT_TUTORIAL_TEST_ENDPOINT", show.await_args.args[1])

    async def report_for_exit(self, status, *, running=False):
        process = Mock()
        process.poll.return_value = None if running else 1
        with (
            patch.object(main, "resource_snapshot", return_value=None),
            patch.object(main.rakbot, "launch", return_value=(process, None)),
            patch.object(main, "read_status", side_effect=[status, {}, {}]),
            patch.object(main, "stop_process", new_callable=AsyncMock),
        ):
            await main.run_slava_test({"bots": {}, "stop_launch": False}, self.chat,
                                      "127.0.0.1", 7777, "Test_User")
        output = self.chat.send_document.await_args.kwargs
        return json.load(output["document"]), output["caption"]

    async def test_handshake_failure_survives_shutdown(self):
        failure = {"code": "handshake_timeout", "stage": "open_connection_reply"}
        report, caption = await self.report_for_exit({
            "state": "handshake_timeout", "in_world": False, "tutorial": "waiting_quest",
            "failure": dict(failure, reason="PRIVATE"),
        })
        self.assertEqual(report["result"], "handshake_timeout")
        self.assertEqual(report["failure"], failure)
        self.assertIn("open_connection_reply", caption)
        self.assertFalse(report["entered_world"])
        self.assertNotIn("PRIVATE", str(report))

    async def test_terminal_state_without_failure_object(self):
        report, _ = await self.report_for_exit({"state": "handshake_timeout"})
        self.assertEqual(report["result"], "handshake_timeout")
        self.assertIsNone(report["last_task"])

    async def test_prize_preview_is_not_a_credit(self):
        events = [{"event": event, "count": 1, "raw": "PRIVATE"} for event in main.SLAVA_CASE_EVENTS]
        events.extend({"event": "story_task"} for _ in range(15))
        report, _ = await self.report_for_exit({"in_world": True, "test_timeline": events})
        self.assertTrue(report["entered_world"])
        self.assertTrue(report["case_menu_seen"])
        self.assertTrue(report["case_result_seen"])
        self.assertTrue(report["reward_list_seen"])
        self.assertFalse(report["reward_verified"])
        self.assertNotIn("PRIVATE", str(report))

    async def test_gift_notifications_stop_waiting_without_claiming_inventory_change(self):
        process = Mock()
        process.poll.return_value = None
        gift = dict(stage="notified", rubles=101, level=4, xp=9)
        status = {"in_world": True, "tutorial_gift": dict(gift, raw="PRIVATE")}
        with (
            patch.object(main, "resource_snapshot", return_value=None),
            patch.object(main.rakbot, "launch", return_value=(process, None)),
            patch.object(main, "read_status", side_effect=[status, {}, {}]),
            patch.object(main, "stop_process", new_callable=AsyncMock) as stop,
        ):
            await main.run_slava_test({"bots": {}, "stop_launch": False}, self.chat,
                                      "127.0.0.1", 7777, "Test_User")
        stop.assert_awaited_once()
        output = self.chat.send_document.await_args.kwargs
        report = json.load(output["document"])
        self.assertEqual(report["result"], "gift_notifications_seen")
        self.assertEqual(report["tutorial_gift"], gift)
        self.assertNotIn("PRIVATE", str(report))
        self.assertFalse(report["reward_verified"])
        self.assertIn("101 руб.", output["caption"])
        self.assertIn("не проверено", output["caption"])

    async def test_partial_gift_evidence_does_not_report_amount(self):
        report, caption = await self.report_for_exit({
            "tutorial_gift": dict(stage="preview", rubles=123, level=2, xp=5)
        })
        self.assertEqual(report["tutorial_gift"], {"stage": "preview"})
        self.assertNotIn("123 руб.", caption)
        self.assertFalse(report["reward_verified"])

    async def test_report_distinguishes_shift_receipt_from_gift(self):
        fields = {"fuel_liters": 37, "fuel_cost": 0, "shift_rubles": 160, "ore_delivered_kg": 10}
        report, caption = await self.report_for_exit({
            "tutorial_work": dict(fields, raw="PRIVATE", shop_repair_requested="PRIVATE")
        })
        self.assertEqual(report["tutorial_work"], fields)
        self.assertIn("37 л", caption)
        self.assertIn("160 руб.", caption)
        self.assertNotIn("PRIVATE", str(report))
        self.assertFalse(report["reward_verified"])

    async def test_only_matching_credit_verifies_tutorial_money(self):
        for delta in (0, 17001, 17000):
            report, caption = await self.report_for_exit({
                "tutorial_gift": dict(stage="notified", rubles=17000, xp=6),
                "tutorial_work": dict(owned_case_used=True, award_rubles=17000,
                                      award_xp=6, verified_money_delta=delta),
            })
            self.assertEqual(report["reward_scope"], "tutorial_money_only")
            self.assertEqual(report["reward_verified"], delta == 17000)
            self.assertEqual("Баланс вырос" in caption, delta == 17000)

    async def test_kiosk_diagnostics_and_mine_wait(self):
        report, caption = await self.report_for_exit({
            "tutorial": "mine_wait_input",
            "test_timeline": [dict(event="kiosk_hint_close_result", attempt=2, queued=True, raw="PRIVATE")]
        })
        self.assertIn("шкалы", caption)
        self.assertIn("kiosk_hint_close_result", str(report))
        self.assertNotIn("PRIVATE", str(report))

    def test_arrival_means_one_waypoint_not_the_whole_drive(self):
        status = dict(tutorial="route_moving", tutorial_task="Ехать на заправку",
                      tutorial_trace=["Движение завершено: arrived"],
                      route_progress=dict(path="fuel", point=25, total=77, reached=False, raw="PRIVATE"))
        summary = main.tutorial_summary(status, True)
        self.assertIn("В пути", summary)
        self.assertIn("25/77", summary)
        self.assertNotIn("Движение завершено", summary)
        snapshot = main.slava_diagnostics(status)
        self.assertNotIn("PRIVATE", str(snapshot))
        self.assertEqual(snapshot["route_progress"]["point"], 25)
        status["tutorial"] = "route_wait_fuel_task"
        status["route_progress"].update(point=77, reached=True)
        summary = main.tutorial_summary(status, True)
        self.assertIn("77/77", summary)
        self.assertIn("ждём задание", summary)
        for stage in ("route_wait_driver", "route_wait_checkpoint", "route_failed", "route_wait_dialog",
                      "story_hint_wait", "fuel_wait_input", "fuel_wait_receipt"):
            self.assertNotIn("Ожидание данных", main.tutorial_summary(dict(tutorial=stage), True))

    async def test_report_for_station_distinguishes_requests_and_receipts(self):
        work = dict(fuel_requested_liters=5, fuel_canister_requested=True, canister_next_task=True,
                    shop_repair_requested=True, repair_next_task=True, repair_hint_requested=True)
        report, caption = await self.report_for_exit({"tutorial_work": work})
        self.assertIn("квитанции АЗС нет", caption)
        self.assertNotIn("Подсказка ремкомплекта закрыта", caption)
        work.update(fuel_liters=5, fuel_cost=0, repair_hint_closed=True)
        report, caption = await self.report_for_exit({"tutorial_work": work})
        self.assertEqual(report["tutorial_work"], work)
        self.assertIn("Подсказка ремкомплекта закрыта", caption)
        self.assertNotIn("квитанции АЗС нет", caption)

    async def test_canister_dialog_does_not_count_as_purchase_confirmation(self):
        work = dict(canister_gps_seen=True, canister_dialog_seen=True, canister_price=500,
                    canister_balance_before=200, fuel_canister_requested=True)
        status = dict(tutorial="canister_purchase_timeout", tutorial_task="Купить канистру с бензином",
                      tutorial_work=work)
        report, caption = await self.report_for_exit(status, running=True)
        self.assertEqual(report["result"], "canister_purchase_timeout")
        self.assertEqual(report["tutorial_work"], work)
        self.assertIn("покупка не подтверждена", caption)
        self.assertIn("500 руб.", caption)
        self.assertIn("200 руб.", caption)
        self.assertNotIn("получено задание на магазин", caption)
        for stage in ("canister_wait_gps", "canister_gps_timeout", "canister_walk_timeout",
                      "canister_wait_purchase", "canister_response_failed"):
            status["tutorial"] = stage
            self.assertNotIn("Ожидание данных", main.tutorial_summary(status, True))

    def test_destination_names_and_waypoint_counts(self):
        for path, name, count in (("first_shop", "24/7", 26), ("styling", "стайлингу", 32),
                                  ("arzamas", "звонка Славы", 33), ("mine_road", "К шахте", 50),
                                  ("mine_park", "парковке шахты", 6), ("home_road", "К Славе", 43),
                                  ("home_park", "парковке у Славы", 26), ("farewell", "Пешком", 12)):
            status = dict(tutorial="route_moving", route_progress=dict(path=path, point=1, total=count))
            summary = main.tutorial_summary(status, True)
            self.assertIn(name, summary)
            self.assertIn(f"1/{count}", summary)
        for stage in ("route_wait_offer", "route_stopping", "route_skip_requested", "route_wait_transfer"):
            self.assertNotIn("Ожидание данных", main.tutorial_summary(dict(tutorial=stage), True))

    async def test_station_timeout_explains_missing_window_without_exposing_raw_data(self):
        work = dict(canister_candidates=1, canister_distance_cm=18, canister_pickup_sent=True)
        status = dict(tutorial="canister_dialog_timeout", tutorial_task="Купить канистру с бензином",
                      tutorial_work=dict(work, canister_dialog_seen="PRIVATE", raw="PRIVATE"),
                      nearby_pickups=[{"private": "PRIVATE"}])
        report, caption = await self.report_for_exit(status, running=True)
        self.assertEqual(report["result"], "canister_dialog_timeout")
        self.assertEqual(report["last_stage"], "canister_dialog_timeout")
        self.assertEqual(report["tutorial_work"], work)
        self.assertIn("окно покупки не появилось", caption)
        self.assertIn("18 см", caption)
        self.assertNotIn("запрошена покупка", caption)
        self.assertNotIn("PRIVATE", str(report))
        self.assertIn("18 см", main.tutorial_summary(status, True))
        for stage in ("canister_pickup_timeout", "canister_dialog_blocked", "canister_wait_contact"):
            status["tutorial"] = stage
            self.assertNotIn("Ожидание данных", main.tutorial_summary(status, True))

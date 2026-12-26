import unittest

from story_progress import StoryProgress


FOREMAN = "Прораб - Кириллыч"
GIFT = "Нажми [Получить], чтобы открыть свой подарок"
NOTICE = "Награды получены в «Добычу»"
CALL = {"o": 1, "h": "Дядя Слава", "b": "Ответить", "t": 7,
        "s": "Нажмите 'Ответить' для ответа на звонок дяди Славы."}


class StoryProgressTests(unittest.TestCase):
    def setUp(self):
        self.p = StoryProgress()

    def test_tour_survives_hidden_hud_until_next_task(self):
        self.p.quest("Войти в шахту")
        self.p.hide(2)
        for i, (line, label) in enumerate((
            ("Ну здарова! Крепыши нам нужны, давай я тебе устрою экскурсию?", "Да"),
            ("Во-первых, тебе нужно переодеться. Тут у нас есть раздевалка.", "Далее"),
            ("Здесь тебе и предстоит попотеть.", "Далее"),
            ("После того как выкопал руду, её нужно отнести на ленту сдачи.", "Далее"),
            ("Ладно... Думаю я тебе все доходчиво объяснил, а там разберешься.", "За работу!"),
        )):
            npc = FOREMAN, line, [{"key": i, "text": label}]
            self.assertEqual(self.p.npc_key(npc, i + 5), i)
            self.p.replies.add(npc[:2])
            self.assertIsNone(self.p.npc_key(npc, i + 6))
        self.p.quest("Переодеться в рабочую форму")
        self.assertIsNone(self.p.npc_key(npc, 15))

    def test_quit_only_at_matching_step_with_distinct_keys(self):
        npc = (FOREMAN, "Уже хочешь <font color='#ff0000'>уволиться</font>? Быстро однако...",
               [{"key": 5, "text": "Остаться"}, {"key": 3, "text": "Уволиться"}])
        self.assertIsNone(self.p.npc_key(npc, 0))
        self.p.quest("Уволиться с работы и сдать форму")
        self.assertEqual(self.p.npc_key(npc, 1), 3)
        self.assertIsNone(self.p.npc_key(("Другой", *npc[1:]), 1))
        self.assertIsNone(self.p.npc_key((FOREMAN, "Перевод?", npc[2]), 1))
        for key in (False, None, -1, 5):
            npc[2][1]["key"] = key
            self.assertIsNone(self.p.npc_key(npc, 2))

    def test_farewell_expires_and_repeated_hide_cannot_extend_it(self):
        npc = "Дядя Слава | Обучение", "Приезжай", [{"key": 2, "text": "Хорошо"}]
        self.p.quest("Вернуться к дяде Славе")
        self.p.hide(0)
        self.assertEqual(self.p.npc_key(npc, 6), 2)
        self.p.hide(25)
        self.assertIsNone(self.p.npc_key(npc, 31))

    def test_one_call_per_task(self):
        for task in ("Отъехать от заправки", "Сесть в автомобиль", "Отправиться в Арзамас",
                     "Выйти из шахты", "Сесть в автомобиль"):
            self.p.quest(task)
            self.p.hide(1)
            self.p.observe_call(CALL, 16)
            self.assertEqual(self.p.take_call(17), 7)
            self.p.quest(task)
            self.p.observe_call(CALL, 18)
            self.assertIsNone(self.p.take_call(19))

    def test_expired_unexpected_cancelled_or_stale_call(self):
        self.p.quest("Сесть в автомобиль")
        for fields in ({"t": True}, {"s": "Подтвердите"}, {"h": "Другой"}, {"b": "Купить"}):
            self.p.observe_call(CALL, 0)
            self.p.observe_call(dict(CALL, **fields), 1)
            self.assertIsNone(self.p.take_call(1))
        self.p.observe_call(CALL, 2)
        self.assertIsNone(self.p.take_call(13))
        self.p.observe_call(CALL, 14)
        self.p.observe_call({"c": 1}, 15)
        self.assertIsNone(self.p.take_call(16))
        self.p.observe_call(CALL, 17)
        self.p.quest("Другое")
        self.assertIsNone(self.p.take_call(18))

    def test_evidence_requires_a_fresh_nonempty_ordered_chain(self):
        self.p.case_menu([1])
        self.p.case_result([2])
        self.p.notification(NOTICE)
        self.assertEqual(self.p.snapshot(), {})
        self.p.quest(GIFT)
        self.p.case_menu([])
        self.p.case_result([2])
        self.p.notification(NOTICE)
        self.assertEqual(self.p.snapshot(), {"stage": "prompt"})
        self.p.case_menu([1])
        self.p.case_result([])
        self.p.notification(NOTICE)
        self.assertEqual(self.p.snapshot(), {"stage": "menu"})
        self.p.case_result([2])
        self.p.notification("Вы получили 496 рублей")
        self.assertEqual(self.p.snapshot(), {"stage": "preview"})
        self.p.quest("Другое")
        self.p.notification(NOTICE)
        self.assertEqual(self.p.snapshot(), {})

    def test_gift_notices_are_not_a_balance_or_a_sum(self):
        self.p.quest(GIFT)
        self.p.hide(1)
        for _ in range(2):
            self.p.quest(GIFT)
            self.p.case_menu([1])
            self.p.case_result([2])
            self.p.notification(NOTICE)
            self.p.notification("Вы получили 123 рублей")
            self.p.notification("{FFFFFF}Получен {85D359}3 {FFFFFF}уровень!")
            self.p.notification("{ffffff}Получено {f7c626}18 {ffffff}ед. опыта")
        self.assertEqual(self.p.snapshot(), {"stage": "notified", "rubles": 123, "level": 3, "xp": 18})


class LateCallTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import Mock
        self.session = Mock()
        self.p = StoryProgress()

    def answer(self, task):
        self.p.quest(task)
        self.p.hide(0)
        self.p.observe_call(CALL, 1)
        self.assertEqual(self.p.take_call(1), 7)

    def test_all_five_calls_use_current_subtitles_once(self):
        calls = (
            ("Отъехать от заправки", ("Алло! Ну что, на месте?", "Тогда канистру прикупи,",
                                    "А, и ремонтный набор не забудь!")),
            ("Сесть в автомобиль", ("Алло! Слушай, а как у тебя с деньгами?", "Вот что, если хочешь заработать")),
            ("Отправиться в Арзамас", ("Алло! Там на шахте мой приятель работает.",
                                       "Если что, он тебя всегда пристроит", "Хороший бригадир,")),
            ("Выйти из шахты", ("Алло! Ну как, ручонки с коленками", "Ладно, возвращайся,")),
            ("Сесть в автомобиль", ("Алло! Учти, что работы у нас разной много.",
                                   "Да и где потратить заработанное", "Хочешь тебе — машина,")),
        )
        for task, lines in calls:
            self.answer(task)
            for i, line in enumerate(lines):
                data = dict(o=1, t="Дядя Слава: " + line, d=3)
                now = 2 + i * 4
                self.p.observe_line(data, now)
                self.p.observe_line(data, now + 1)
                self.assertEqual(self.p.call_tick(self.session, now + 2.9), "story_call_listening")
                self.assertEqual(self.p.call_tick(self.session, now + 3), "story_call_line_sent")
                self.p.observe_line(data, now + 3)
                self.assertNotEqual(self.p.call_tick(self.session, now + 3.1), "story_call_line_sent")
            self.assertEqual(self.p.call_tick(self.session, 20), "story_call_wait_task")
        self.assertEqual(self.session.send_json.call_count, 13)

    def test_missing_unknown_out_of_order_or_closed_line_never_advances(self):
        first = dict(o=1, t="Дядя Слава: Алло! Ну что, на месте?", d=4)
        self.p.observe_line(first, 0)
        self.answer("Отъехать от заправки")
        for data in (dict(first, t="Дядя Слава: Тогда канистру прикупи"), dict(first, t="Другой"),
                     dict(first, d=True), dict(first, d=float('nan')), dict(first, d=-1)):
            self.p.observe_line(data, 2)
            self.assertEqual(self.p.call_tick(self.session, 6), "story_call_wait_line")
        self.p.observe_line(first, 7)
        self.p.observe_line({"c": 1}, 8)
        self.assertEqual(self.p.call_tick(self.session, 12), "story_call_wait_line")
        self.assertEqual(self.p.call_tick(self.session, 31), "story_call_timeout")
        self.session.send_json.assert_not_called()

    def test_station_final_line_closed_after_its_duration_between_ticks(self):
        self.answer("Отъехать от заправки")
        for i, line in enumerate(("Алло! Ну что, на месте?", "Тогда канистру прикупи",
                                  "А, и ремонтный набор не забудь")):
            now = 2 + i * 4
            self.p.observe_line(dict(o=1, t="Дядя Слава: " + line, d=3), now)
            if i == 2:
                self.p.observe_line({"c": 1}, now + 3.01)
                self.assertFalse(self.p.station_call_complete(now + 3.02))
            self.assertEqual(self.p.call_tick(self.session, now + 3.1), "story_call_line_sent")
        self.assertTrue(self.p.station_call_complete(15))
        self.assertEqual(self.session.send_json.call_count, 3)

    def test_station_call_needs_three_successful_lines_before_deadline(self):
        self.answer("Отъехать от заправки")
        self.assertFalse(self.p.station_call_active(1))
        for i, line in enumerate(("Алло! Ну что, на месте?", "Тогда канистру прикупи",
                                  "А, и ремонтный набор не забудь")):
            now = 2 + i * 4
            self.p.observe_line(dict(o=1, t="Дядя Слава: " + line, d=3), now)
            self.assertTrue(self.p.station_call_active(now))
            self.assertFalse(self.p.station_call_complete(now))
            self.assertEqual(self.p.call_tick(self.session, now + 3), "story_call_line_sent")
        self.assertTrue(self.p.station_call_complete(15))
        self.assertFalse(self.p.station_call_complete(31))
        self.p.quest("Купить канистру с бензином")
        self.assertFalse(self.p.station_call_complete(16))

    def test_rejected_last_line_does_not_unlock_canister(self):
        self.answer("Отъехать от заправки")
        self.session.send_json.side_effect = [True, True, False]
        for now, line in enumerate(("Алло! Ну что, на месте?", "Тогда канистру прикупи",
                                     "А, и ремонтный набор не забудь"), 2):
            self.p.observe_line(dict(o=1, t="Дядя Слава: " + line, d=1), now)
            state = self.p.call_tick(self.session, now + 1)
        self.assertEqual(state, "story_call_failed")
        self.assertFalse(self.p.station_call_complete(6))

    def test_new_task_cancels_pending_line(self):
        self.answer("Отъехать от заправки")
        self.p.observe_line(dict(o=1, t="Дядя Слава: Алло! Ну что, на месте?", d=5), 2)
        self.p.quest("Купить канистру с бензином")
        self.assertIsNone(self.p.call_tick(self.session, 10))
        self.session.send_json.assert_not_called()

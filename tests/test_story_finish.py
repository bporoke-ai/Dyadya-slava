import unittest
from unittest.mock import Mock

from story_finish import Finish, RETURN
from story_paths import POINTS
from story_progress import GIFT
from story_work import TutorialWork, FUEL


def reward(text):
    return dict(dialog_id=0, dialog_style=0, dialog_title="{E0584B}Награда", dialog_info=text,
                dialog_button1="Отлично", dialog_button2="")


GRANT = reward('Вы получили {FFFF00}награду{FFFFFF} за прохождение этапа обучения:\n\n1. Кейс "Бомжа"')
FINAL = reward("Вы получили награду за прохождение обучения:\n1. 17.000 рублей\n"
               "2. 6 ед. опыта\n3. Права категории B на 3 дня\n4. Купон x2 на 7 дней")
HOME = dict(o=1, pg=1, tab=1, cdata=[dict(id=k, n=1) for k in range(1, 5)])
MENU = dict(o=1, t=1, cs=2, cc=[dict(id=2, cot=1)], bc=500)
PREVIEW = dict(t=2, s=1, pr=[88], bc=500)
DEBIT = dict(t=3, s=1, cc=[dict(id=2, cot=0)])


class FinishTests(unittest.TestCase):
    def setUp(self):
        self.f = Finish()
        self.api = Mock()
        self.api.is_connected.return_value = True
        self.api.GetDialog.return_value = GRANT
        self.api.getbotmoney.return_value = 800
        self.notices = {}
        self.session = Mock()

    def tick(self, t=1):
        return self.f.tick(self.api, self.session, self.notices, t)

    def home(self):
        self.f.quest("выйти из шахты")
        self.f.quest(RETURN)
        self.f.shown(GRANT)
        self.assertEqual(self.tick(), "gift_wait_prompt")
        self.f.quest(GIFT)

    def menu(self):
        self.home()
        self.f.ui(127, HOME, 0)
        self.assertEqual(self.tick(), "gift_wait_card")
        self.f.ui(127, dict(cmd=4, id=4, pg=1), 0)
        self.f.ui(128, dict(o=1, tit="Сезонный Билет гонщика"), 0)
        self.assertEqual(self.tick(), "gift_wait_menu")

    def test_no_case_on_ordinary_shop_or_before_mine(self):
        self.f.quest(RETURN)
        self.f.shown(GRANT)
        self.f.quest(GIFT)
        self.f.ui(127, HOME, 0)
        self.f.ui(73, MENU, 0)
        self.assertIsNone(self.tick())
        self.api.CaseOpen.assert_not_called()
        self.session.send_json.assert_not_called()

    def test_foreign_or_priced_card(self):
        self.home()
        page = dict(HOME, cdata=HOME["cdata"][:3] + [dict(id=4, n=1, price=1)])
        self.f.ui(127, page, 0)
        self.assertEqual(self.tick(), "gift_blocked")
        self.session.send_json.assert_not_called()

    def test_consumed_ambiguous_or_malformed_menu_never_opens(self):
        for rows in ([], [dict(id=2,cot=0)], [dict(id=2,cot=2)], [dict(id=2,cot=True)],
                     [dict(id=2,cot=1),dict(id=3,cot=1)], [dict(id=2,cot=1)]*2):
            with self.subTest(rows=rows):
                self.setUp()
                self.menu()
                self.f.ui(73, dict(MENU, cc=rows), 1)
                self.assertEqual(self.tick(), "gift_blocked")
                self.api.CaseOpen.assert_not_called()

    def test_recheck_ownership_before_dispatch(self):
        self.menu()
        self.f.ui(73, MENU, 0)
        self.f.ui(73, DEBIT, 0)
        self.assertEqual(self.tick(), "gift_blocked")
        self.api.CaseOpen.assert_not_called()

    def test_changed_balance_blocks_collection(self):
        self.menu()
        self.f.ui(73, MENU, 1)
        self.tick()
        self.f.ui(73, dict(PREVIEW, bc=400), 2)
        self.assertEqual(self.tick(), "gift_blocked")
        self.api.CaseCollectReward.assert_not_called()

    def test_refused_submission_is_terminal(self):
        self.menu()
        self.api.CaseOpen.return_value = False
        self.f.ui(73, MENU, 0)
        self.assertEqual(self.tick(), "gift_blocked")
        self.assertEqual(self.tick(), "gift_blocked")
        self.api.CaseOpen.assert_called_once()

    def test_require_real_money_delta_and_notifications(self):
        self.menu()
        for data in (MENU, MENU, PREVIEW, PREVIEW, DEBIT, DEBIT):
            self.f.ui(73, data, 1)
            self.tick()
        self.api.CaseOpen.assert_called_once_with(2, skip_animation=False)
        self.api.CaseCollectReward.assert_called_once_with([88])
        self.api.CaseMenuClose.assert_called_once()
        self.assertEqual(self.f.report, {"owned_case_used": True})
        self.f.ui(87, {"o": 1, "id": 3}, 2)
        self.assertEqual(self.tick(4), "gift_hint")
        self.assertEqual(self.tick(5), "gift_wait_final")
        self.f.shown(FINAL)
        self.api.GetDialog.return_value = FINAL
        self.assertEqual(self.tick(), "gift_wait_credit")
        self.notices.update(rubles=17000, xp=6)
        self.assertEqual(self.tick(), "gift_wait_credit")
        self.api.getbotmoney.return_value = 17799
        self.assertEqual(self.tick(), "gift_wait_credit")
        self.api.getbotmoney.return_value = 17800
        self.notices.clear()
        self.assertEqual(self.tick(), "gift_wait_credit")
        self.notices.update(rubles=17000, xp=6)
        self.assertEqual(self.tick(), "gift_verified")
        self.assertEqual(self.f.report["verified_money_delta"], 17000)
        self.assertEqual(self.api.SendDialogResponse.call_count, 2)


class FuelTests(unittest.TestCase):
    def setUp(self):
        self.api, self.session, self.work = Mock(), Mock(), TutorialWork()
        self.work.quest(FUEL)
        self.api.is_connected.return_value = True
        self.api.getbotposition.return_value = POINTS["fuel"][-1]
        self.api.getbotsyncstate.return_value = "vehicle"
        self.api.getbotinterior.return_value = 0
        self.api.getbottargetposition.return_value = None
        self.api.getbotmoney.return_value = 200
        self.offer = dict(o=1, m=112, ma=[25]*5, r=1, v=1,
                          h="Рекомендуемый тип топлива: [color=#ffc700]95[/color]")

    def test_one_request_not_a_receipt(self):
        for _ in range(2):
            self.work.ui(2, self.offer, 0)
            self.assertEqual(self.work.fuel_tick(self.api,self.session,1), "fuel_wait_receipt")
        self.session.send_json.assert_called_once_with(2, dict(f=1, t=0, v=5),
                                                       packet_name="interface_tutorial_fuel")
        self.assertNotIn("fuel_liters", self.work.report)
        self.work.game_text("Сумма: 0 rub Литров: 5")
        self.assertEqual(self.work.report["fuel_liters"], 5)

    def test_no_unsafe_or_stale_fuel_requests(self):
        for bad in (dict(ma=[1, 26, 3, 4, 5]), dict(r=2), dict(m=0), dict(v=0),
                    dict(h="Рекомендуемый тип топлива: 98"),dict(r=True)):
            self.work.ui(2,dict(self.offer,**bad),0)
            self.work.fuel_tick(self.api,self.session,1)
        self.work.ui(2, self.offer, 0)
        self.api.getbotsyncstate.return_value = "onfoot"
        self.assertEqual(self.work.fuel_tick(self.api,self.session,1), "fuel_wait_station")
        self.api.getbotsyncstate.return_value = "vehicle"
        self.api.getbotmoney.return_value = 12
        self.assertEqual(self.work.fuel_tick(self.api,self.session,1), "fuel_insufficient_funds")
        self.assertEqual(self.work.fuel_tick(self.api,self.session,12), "fuel_offer_expired")
        self.session.send_json.assert_not_called()

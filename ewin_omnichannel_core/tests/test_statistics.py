from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .common import OmnichannelCase

NOW = "2026-12-11 12:00:00"  # UTC; 15:00 in Moscow, the user's timezone


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestStatistics(OmnichannelCase):
    """A known week of requests and the numbers it must give.

    In the last 7 days (5 to 11 December, Moscow): Anna answered one request
    in 60 s and closed it after an hour, Bob one in 180 s, closed after two
    hours, the bot alone answered a third, nobody the fourth. A week earlier:
    one request.
    """

    def setUp(self):
        super().setUp()
        self.env.user.tz = "Europe/Moscow"
        self.Stats = self.env["omnichannel.statistics"]
        self.Episode = self.env["omnichannel.episode"]
        self.account = self.env["omnichannel.account"].create({
            "name": "Stats", "channel_id": self.channel.id})
        self.anna = new_test_user(self.env, login="anna", name="Anna",
                                  groups="base.group_user,ewin_omnichannel_core.group_omni_operator")
        self.bob = new_test_user(self.env, login="bob", name="Bob",
                                 groups="base.group_user,ewin_omnichannel_core.group_omni_operator")
        self.e_anna = self._episode(
            "2026-12-10 09:00:00", reply="2026-12-10 09:01:00", person=self.anna,
            closed="2026-12-10 10:00:00")
        self.e_bob = self._episode(
            "2026-12-09 09:00:00", reply="2026-12-09 09:03:00", person=self.bob,
            closed="2026-12-09 11:00:00")
        self.e_bot = self._episode("2026-12-08 09:00:00", bot="2026-12-08 09:00:05")
        self.e_none = self._episode("2026-12-07 09:00:00")
        self.e_before = self._episode("2026-12-01 09:00:00")

    def _conversation(self, account=None, **vals):
        account = account or self.account
        if "identity_id" not in vals:
            self._customers = getattr(self, "_customers", 0) + 1
            vals["identity_id"] = self.env["omnichannel.identity"].create({
                "account_id": account.id, "external_id": f"customer-{self._customers}"}).id
        return self.env["omnichannel.conversation"].create({
            "name": "Customer", "account_id": account.id, **vals})

    def _episode(self, started, reply=None, person=None, bot=None, closed=None,
                 conversation=None, **vals):
        """A request written as it would be at the end of its life."""
        vals.update(conversation_id=(conversation or self._conversation()).id,
                    started_at=started)
        if bot:
            vals.update(first_reply_at=bot, bot_replied=True)
        if reply:
            vals.update(first_reply_at=vals.get("first_reply_at") or reply,
                        first_operator_reply_at=reply, responder_id=person.id,
                        operator_replied=True)
        if closed:
            vals.update(closed_at=closed, closed_by=(person or self.env.user).id)
        return self.Episode.create(vals)

    def test_tiles_on_a_known_set(self):
        tiles = self.Stats.get_overview("7d")["tiles"]
        self.assertEqual(tiles["requests"]["value"], 4)
        self.assertEqual(tiles["requests"]["previous"], 1)
        self.assertEqual((tiles["answered"]["value"], tiles["answered"]["total"]), (3, 4))
        self.assertEqual(tiles["first_response"]["value"], 120, "the median of 60 and 180")
        self.assertEqual(tiles["resolution"]["value"], 5400, "the median of 3600 and 7200")
        self.assertEqual((tiles["bot_only"]["value"], tiles["bot_only"]["total"]), (1, 4))

    def test_every_number_matches_its_list(self):
        overview = self.Stats.get_overview("7d")
        Conversation = self.env["omnichannel.conversation"]
        tiles = overview["tiles"]
        self.assertEqual(self.Episode.search_count(tiles["requests"]["domain"]),
                         tiles["requests"]["value"])
        self.assertEqual(self.Episode.search_count(tiles["answered"]["domain"]),
                         tiles["answered"]["total"] - tiles["answered"]["value"])
        self.assertEqual(self.Episode.search_count(tiles["first_response"]["domain"]), 2)
        self.assertEqual(self.Episode.search_count(tiles["resolution"]["domain"]), 2)
        self.assertEqual(self.Episode.search_count(tiles["bot_only"]["domain"]),
                         tiles["bot_only"]["value"])
        self.assertEqual(Conversation.search_count(tiles["waiting"]["domain"]),
                         tiles["waiting"]["value"])
        for row in overview["series"] + overview["channels"] + overview["topics"]["rows"]:
            self.assertEqual(self.Episode.search_count(row["domain"]), row["value"], row)
        for row in overview["operators"]:
            self.assertEqual(self.Episode.search_count(row["domain"]), row["requests"], row)

    def test_series_has_every_day_of_the_period(self):
        series = self.Stats.get_overview("7d")["series"]
        self.assertEqual([r["key"] for r in series], [
            "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08",
            "2026-12-09", "2026-12-10", "2026-12-11"])
        self.assertEqual([r["value"] for r in series], [0, 0, 1, 1, 1, 1, 0])

    def test_today_is_by_the_hour(self):
        self._episode("2026-12-11 06:30:00")  # 09:30 in Moscow
        overview = self.Stats.get_overview("today")
        self.assertEqual(overview["period"]["bucket"], "hour")
        self.assertEqual(len(overview["series"]), 24)
        self.assertEqual([r["key"] for r in overview["series"] if r["value"]], ["2026-12-11T09+0300"])

    def test_period_and_days_follow_the_user_timezone(self):
        late = self._episode("2026-12-10 20:30:00")      # 23:30 on the 10th in Moscow
        after = self._episode("2026-12-10 21:30:00")     # 00:30 on the 11th in Moscow
        tenth = self.Stats.get_overview("custom", "2026-12-10", "2026-12-10")
        self.assertEqual(tenth["tiles"]["requests"]["value"], 2, "Anna's and the late one")
        self.assertEqual(self.Episode.search(tenth["tiles"]["requests"]["domain"]),
                         self.e_anna | late)
        eleventh = self.Stats.get_overview("custom", "2026-12-11", "2026-12-11")
        self.assertEqual(self.Episode.search(eleventh["tiles"]["requests"]["domain"]), after)

    def test_median_even_and_odd(self):
        third = self._episode("2026-12-06 09:00:00", reply="2026-12-06 09:10:00", person=self.anna)
        answered = self.e_anna | self.e_bob
        self.assertEqual(self.Stats._omni_median(answered.ids, "first_response_seconds"), 120)
        self.assertEqual(
            self.Stats._omni_median((answered | third).ids, "first_response_seconds"), 180)
        self.assertIsNone(self.Stats._omni_median([], "first_response_seconds"))

    def test_empty_period(self):
        overview = self.Stats.get_overview("custom", "2020-01-01", "2020-01-07")
        self.assertEqual(overview["tiles"]["requests"]["value"], 0)
        self.assertIsNone(overview["tiles"]["first_response"]["value"])
        self.assertIsNone(overview["tiles"]["resolution"]["value"])
        self.assertEqual(len(overview["series"]), 7)
        self.assertEqual(overview["operators"], [])

    def test_long_custom_period_is_by_the_week(self):
        overview = self.Stats.get_overview("custom", "2026-09-01", "2026-12-11")
        self.assertEqual(overview["period"]["bucket"], "week")
        self.assertEqual(sum(r["value"] for r in overview["series"]), 5)

    def test_time_to_resolve_counts_requests_someone_closed(self):
        """A request that ended in silence was not resolved: it stays out
        of Time to resolve and its list."""
        self._episode("2026-12-08 09:00:00", reply="2026-12-08 09:01:00", person=self.anna,
                      closed_at="2026-12-08 09:01:00")
        tile = self.Stats.get_overview("7d")["tiles"]["resolution"]
        self.assertEqual(tile["value"], 5400)
        self.assertEqual(self.Episode.search_count(tile["domain"]), 2)

    def test_topics_past_the_top_five_are_other(self):
        """Six tags: the five biggest by name, the rest as Other, and Other's
        number is its list's."""
        Tag = self.env["omnichannel.tag"]
        for i, name in enumerate(["A", "B", "C", "D", "E", "F"]):
            tag = Tag.create({"name": f"Topic {name}"})
            for _n in range(6 - i):
                self._episode("2026-12-10 09:00:00", conversation=self._conversation(tag_ids=[tag.id]))
        rows = self.Stats.get_overview("7d")["topics"]["rows"]
        self.assertEqual([r["name"] for r in rows][:5],
                         ["Topic A", "Topic B", "Topic C", "Topic D", "Topic E"])
        other = rows[5]
        self.assertEqual((other["name"], other["value"]), ("Other", 1))
        self.assertEqual(self.Episode.search_count(other["domain"]), 1)

    @freeze_time("2026-10-25 12:00:00")
    def test_the_day_the_clocks_go_back_has_25_hours(self):
        """Berlin, 25 October: 02:00 comes twice. Every hour has its bar and
        a request in the repeated hour is counted."""
        self.env.user.tz = "Europe/Berlin"
        self._episode("2026-10-25 00:30:00")  # 02:30 summer time, before the clocks go back
        series = self.Stats.get_overview("today")["series"]
        self.assertEqual(len(series), 25)
        self.assertEqual(sum(r["value"] for r in series), 1)
        self.assertEqual(len({r["key"] for r in series}), 25)

    def test_a_channel_of_an_archived_account_can_be_picked(self):
        """Its requests are still in the history, so its channel stays in
        the filter."""
        channel = self.env["omnichannel.channel"].create({"name": "Old line", "code": "old_line"})
        self.env["omnichannel.account"].create(
            {"name": "Gone", "channel_id": channel.id, "active": False})
        names = [c["name"] for c in self.Stats.get_filters()["channels"]]
        self.assertIn("Old line", names)

    def test_the_requests_list_shows_a_persons_first_reply(self):
        """The First response tile is a person's: its list shows when a
        person first replied, not the bot's instant answer."""
        arch = self.Episode.get_view(
            self.env.ref("ewin_omnichannel_core.view_episode_list").id, "list")["arch"]
        fields_shown = etree.fromstring(arch).xpath("//field/@name")
        self.assertIn("first_operator_reply_at", fields_shown)
        self.assertNotIn("first_reply_at", fields_shown)

    def test_a_custom_period_is_two_years_at_most(self):
        """A year typed digit by digit passes through 0002: such a period is
        refused rather than counted week by week for two thousand years."""
        self.Stats.get_overview("custom", "2025-01-01", "2026-12-11")
        with self.assertRaises(UserError):
            self.Stats.get_overview("custom", "0002-12-11", "2026-12-11")

    def test_a_malformed_date_is_refused_plainly(self):
        with self.assertRaises(UserError):
            self.Stats.get_overview("custom", "2026-13-45", "2026-12-11")

    def test_an_operator_reads_only_the_requests_of_conversations_he_sees(self):
        """Requests follow their conversation: an operator sees those of his
        own, unassigned and team conversations, a manager all of them."""
        theirs = self._episode("2026-12-10 09:00:00",
                               conversation=self._conversation(operator_id=self.bob.id))
        free = self._episode("2026-12-10 09:00:00")
        visible = self.Episode.with_user(self.anna).search([])
        self.assertIn(free, visible)
        self.assertNotIn(theirs, visible)
        manager = new_test_user(self.env, login="boss_all", tz="Europe/Moscow",
                                groups="base.group_user,ewin_omnichannel_core.group_omni_manager")
        self.assertIn(theirs, self.Episode.with_user(manager).search([]))

    def test_waiting_counts_from_the_oldest_unanswered_message(self):
        identity = self.env["omnichannel.identity"].create(
            {"account_id": self.account.id, "external_id": "waiting"})
        conv = self._conversation(identity_id=identity.id)
        service = self.env["omnichannel.message.service"]
        for when, ext in (("2026-12-11 11:40:00", "w1"), ("2026-12-11 11:55:00", "w2")):
            with freeze_time(when):
                service.create_inbound(conv, {"text": "hello?", "type": "text",
                                              "external_message_id": ext})
        waiting = self.Stats.get_overview("7d")["tiles"]["waiting"]
        self.assertEqual(waiting["value"], 1)
        self.assertEqual(waiting["longest"], 1200)

    def test_channels(self):
        channels = self.Stats.get_overview("7d")["channels"]
        self.assertEqual([(r["id"], r["value"], r["first_response"]) for r in channels],
                         [(self.channel.id, 4, 120)])

    def test_operators_and_the_bot(self):
        rows = {r["name"]: r for r in self.Stats.get_overview("7d")["operators"]}
        self.assertEqual(
            (rows["Anna"]["requests"], rows["Anna"]["first_response"],
             rows["Anna"]["closed"], rows["Anna"]["resolution"]), (1, 60, 1, 3600))
        self.assertEqual((rows["Bob"]["requests"], rows["Bob"]["closed"]), (1, 1))
        bot = next(r for r in rows.values() if not r["id"])
        self.assertEqual((bot["requests"], bot["first_response"]), (1, 5))
        self.assertIsNone(bot["closed"])

    def test_operator_filter(self):
        overview = self.Stats.get_overview("7d", operator_id=self.anna.id)
        self.assertEqual(overview["tiles"]["requests"]["value"], 1)
        self.assertTrue(all(r["id"] for r in overview["operators"]), "no bot row then")

    def test_channel_filter(self):
        other = self.env["omnichannel.channel"].create({"name": "Other", "code": "other"})
        account = self.env["omnichannel.account"].create({"name": "O", "channel_id": other.id})
        self._episode("2026-12-10 09:00:00", conversation=self._conversation(account))
        self.assertEqual(self.Stats.get_overview("7d")["tiles"]["requests"]["value"], 5)
        self.assertEqual(
            self.Stats.get_overview("7d", channel_id=other.id)["tiles"]["requests"]["value"], 1)

    def test_other_company_is_not_counted(self):
        company = self.env["res.company"].create({"name": "Elsewhere"})
        account = self.env["omnichannel.account"].create({
            "name": "Away", "channel_id": self.channel.id, "company_id": company.id})
        self._episode("2026-12-10 09:00:00", conversation=self._conversation(account))
        manager = new_test_user(self.env, login="boss", tz="Europe/Moscow",
                                groups="base.group_user,ewin_omnichannel_core.group_omni_manager")
        overview = self.Stats.with_user(manager).get_overview("7d")
        self.assertEqual(overview["tiles"]["requests"]["value"], 4)

    def test_tags_then_close_reasons_then_nothing(self):
        self.assertIsNone(self.Stats.get_overview("7d")["topics"]["kind"])
        Reason = self.env["omnichannel.close.reason"]
        self.e_anna.close_reason_id = Reason.create({"name": "Solved"})
        self.e_bob.close_reason_id = Reason.create({"name": "Spam"})
        topics = self.Stats.get_overview("7d")["topics"]
        self.assertEqual(topics["kind"], "reasons")
        self.assertEqual(sorted(r["name"] for r in topics["rows"]), ["Solved", "Spam"])
        tag = self.env["omnichannel.tag"].create({"name": "Prices"})
        self.e_bot.conversation_id.tag_ids = tag
        topics = self.Stats.get_overview("7d")["topics"]
        self.assertEqual(topics["kind"], "tags")
        self.assertEqual([(r["name"], r["value"]) for r in topics["rows"]], [("Prices", 1)])

    def _message(self, when, direction="inbound", state=None, conversation=None, **vals):
        """A message that arrived or went out at ``when``."""
        vals["received_at" if direction == "inbound" else "sent_at"] = when
        return self.env["omnichannel.message"].create({
            "conversation_id": (conversation or self.e_none.conversation_id).id,
            "direction": direction,
            "sender_type": "customer" if direction == "inbound" else "operator",
            "state": state or ("received" if direction == "inbound" else "sent"), **vals})

    def test_messages_by_day_count_what_came_in_and_what_went_out(self):
        """A note goes nowhere, a scheduled, cancelled or failed reply never
        reached the customer: none of them is a message sent."""
        self._message("2026-12-09 22:30:00")  # 01:30 on the 10th in Moscow
        self._message("2026-12-10 09:00:00")
        self._message("2026-12-10 09:01:00", "outbound")
        self._message("2026-12-10 09:01:00", "outbound", state="read")
        self._message("2026-12-10 09:02:00", "outbound", is_internal=True)
        self._message("2026-12-10 09:02:00", "outbound", state="cancelled")
        self._message("2026-12-10 09:02:00", "outbound", state="failed")
        self._message("2026-12-10 09:02:00", "outbound", state="scheduled",
                      scheduled_at="2026-12-12 09:00:00")
        self._message("2026-12-04 09:00:00")  # before the period
        rows = self.Stats.get_overview("7d")["messages"]
        self.assertEqual([r["key"] for r in rows][-2:], ["2026-12-10", "2026-12-11"])
        self.assertEqual(len(rows), 7)
        self.assertEqual([(r["inbound"], r["outbound"]) for r in rows],
                         [(0, 0)] * 5 + [(2, 2), (0, 0)])
        for row in rows:
            self.assertEqual(self.env["omnichannel.message"].search_count(row["domain"]),
                             row["inbound"] + row["outbound"], row)

    def test_messages_follow_the_filters(self):
        mine = self._conversation(operator_id=self.anna.id)
        self._message("2026-12-10 09:00:00", conversation=mine)
        self._message("2026-12-10 09:00:00")
        other = self.env["omnichannel.channel"].create({"name": "Other", "code": "other"})

        def total(**filters):
            return sum(r["inbound"] for r in self.Stats.get_overview("7d", **filters)["messages"])
        self.assertEqual(total(), 2)
        self.assertEqual(total(operator_id=self.anna.id), 1)
        self.assertEqual(total(channel_id=self.channel.id), 2)
        self.assertEqual(total(channel_id=other.id), 0)

    def test_messages_of_another_company_are_not_counted(self):
        company = self.env["res.company"].create({"name": "Elsewhere"})
        account = self.env["omnichannel.account"].create({
            "name": "Away", "channel_id": self.channel.id, "company_id": company.id})
        self._message("2026-12-10 09:00:00", conversation=self._conversation(account))
        self._message("2026-12-10 09:00:00")
        manager = new_test_user(self.env, login="boss_msg", tz="Europe/Moscow",
                                groups="base.group_user,ewin_omnichannel_core.group_omni_manager")
        rows = self.Stats.with_user(manager).get_overview("7d")["messages"]
        self.assertEqual(sum(r["inbound"] for r in rows), 1)

    def test_first_response_by_day(self):
        """The median of the day's requests a person answered; a day without
        one has no time rather than a zero."""
        self._episode("2026-12-10 11:00:00", reply="2026-12-10 11:05:00", person=self.bob)
        rows = self.Stats.get_overview("7d")["series"]
        self.assertEqual([r["first_response"] for r in rows],
                         [None, None, None, None, 180, 180, None])
        self.assertEqual([self.Episode.search_count(r["answered_domain"]) for r in rows],
                         [0, 0, 0, 0, 1, 2, 0])

    def test_statistics_is_one_page_without_a_submenu(self):
        menu = self.env.ref("ewin_omnichannel_core.menu_omni_reporting")
        self.assertFalse(menu.child_id)
        self.assertEqual(menu.action, self.env.ref("ewin_omnichannel_core.action_statistics"))
        self.assertEqual(menu.action.tag, "ewin_omnichannel_core.statistics")

    def test_filters_offer_the_channels_in_use_and_the_operators(self):
        filters = self.Stats.get_filters()
        self.assertIn(self.channel.id, [c["id"] for c in filters["channels"]])
        names = [u["name"] for u in filters["operators"]]
        self.assertIn("Anna", names)
        self.assertIn("Bob", names)

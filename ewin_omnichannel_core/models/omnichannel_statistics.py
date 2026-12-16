from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, time, timedelta
from statistics import median as median_of

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

# What a median may be taken of: fixed SQL over omnichannel_episode, never
# anything a caller sends.
MEDIAN_EXPRESSIONS = {
    "first_response_seconds": "first_response_seconds",
    "resolution_seconds": "EXTRACT(EPOCH FROM closed_at - started_at)",
    "first_reply_seconds": "EXTRACT(EPOCH FROM first_reply_at - started_at)",
}
PERIOD_DAYS = {"7d": 7, "30d": 30}
MAX_CUSTOM_DAYS = 731  # two years, a leap day included
WEEKLY_AFTER_DAYS = 60
TOPICS_SHOWN = 5


class OmnichannelStatistics(models.AbstractModel):
    """The Statistics page's numbers for a period, in one call.

    Everything but the "waiting now" tile and the messages by day counts
    requests (``omnichannel.episode``). Each number comes with the domain that lists
    exactly the records it was made of: the page opens that list on a click,
    so the number and the list cannot disagree. Records are always fetched
    through ``search`` (record rules apply); the aggregates then run in SQL
    over those ids, never in a loop over records.
    """

    _name = "omnichannel.statistics"
    _description = "Inbox Statistics"

    @api.model
    def get_overview(self, period="7d", date_from=None, date_to=None,
                     channel_id=None, operator_id=None):
        bounds = self._omni_period(period, date_from, date_to)
        start, end, prev_start = bounds["start"], bounds["end"], bounds["prev_start"]
        base = self._omni_base_domain(channel_id, operator_id)
        started = base + self._omni_between("started_at", start, end)
        started_before = base + self._omni_between("started_at", prev_start, start)
        # Resolved means someone closed it: a request that ended in silence was not.
        closed = base + self._omni_between("closed_at", start, end) + [("closed_by", "!=", False)]
        closed_before = (base + self._omni_between("closed_at", prev_start, start)
                         + [("closed_by", "!=", False)])
        answered_by_person = [("first_operator_reply_at", "!=", False)]
        bot_only = [("bot_replied", "=", True), ("operator_replied", "=", False)]

        Episode = self.env["omnichannel.episode"]
        requests = Episode.search(started)
        replied = requests.filtered("first_reply_at")
        responded = requests.filtered("first_operator_reply_at")
        bot_alone = requests.filtered(lambda e: e.bot_replied and not e.operator_replied)
        resolved = Episode.search(closed)
        median = self._omni_median
        buckets = self._omni_buckets(bounds)
        tiles = {
            "requests": {"value": len(requests),
                         "previous": Episode.search_count(started_before),
                         "domain": started},
            "answered": {"value": len(replied), "total": len(requests),
                         "domain": started + [("first_reply_at", "=", False)]},
            "first_response": {
                "value": median(responded.ids, "first_response_seconds"),
                "previous": median(Episode.search(started_before + answered_by_person).ids,
                                   "first_response_seconds"),
                "domain": started + answered_by_person},
            "resolution": {
                "value": median(resolved.ids, "resolution_seconds"),
                "previous": median(Episode.search(closed_before).ids, "resolution_seconds"),
                "domain": closed},
            "bot_only": {"value": len(bot_alone), "total": len(requests),
                         "domain": started + bot_only},
            "waiting": self._omni_waiting(channel_id, operator_id),
        }
        return {
            "period": {"start": bounds["first_day"].isoformat(),
                       "end": bounds["last_day"].isoformat(),
                       "bucket": bounds["bucket"]},
            "tiles": tiles,
            "series": self._omni_series(requests, responded, base, base + answered_by_person, buckets),
            "messages": self._omni_messages(buckets, channel_id, operator_id),
            "channels": self._omni_channels(requests, responded, started),
            "operators": self._omni_operators(
                requests, responded, resolved, started, closed, bot_alone,
                bot_only, with_bot=not operator_id),
            "topics": self._omni_topics(requests, resolved, started, closed),
        }

    @api.model
    def get_filters(self):
        """What the page's filters offer: the channels of the accounts in use
        and the people who answer customers."""
        # an archived account's requests are still in the history
        channels = self.env["omnichannel.account"].with_context(active_test=False).search([]).channel_id
        operators = self.env["res.users"].search([
            ("share", "=", False),
            ("all_group_ids", "in", self.env.ref("ewin_omnichannel_core.group_omni_operator").id),
        ], order="name")
        return {
            "channels": [{"id": c.id, "name": c.display_name} for c in channels.sorted("name")],
            "operators": [{"id": u.id, "name": u.name} for u in operators],
        }

    # -- the period ---------------------------------------------------------

    @api.model
    def _omni_tz(self):
        return pytz.timezone(self.env.context.get("tz") or self.env.user.tz or "UTC")

    @api.model
    def _omni_period(self, period, date_from=None, date_to=None):
        """The local days of ``period`` and their bounds in UTC.

        "today", "7d" and "30d" end with today; "custom" spans ``date_from``
        to ``date_to``, both included. The previous period is as long and
        ends where this one starts. Returns a dict: ``first_day``,
        ``last_day`` (local dates), ``start``, ``end``, ``prev_start`` (naive
        UTC datetimes) and ``bucket`` ("hour", "day" or "week").
        """
        tz = self._omni_tz()
        today = datetime.now(tz).date()
        if period == "today":
            first_day = last_day = today
        elif period in PERIOD_DAYS:
            first_day, last_day = today - timedelta(days=PERIOD_DAYS[period] - 1), today
        elif period == "custom" and date_from and date_to:
            try:
                first_day, last_day = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
            except ValueError:
                raise UserError(_("Pick the period's dates in the calendar.")) from None
            if last_day < first_day:
                raise UserError(_("The period ends before it starts."))
            if (last_day - first_day).days >= MAX_CUSTOM_DAYS:
                raise UserError(_("A period can be two years long at most."))
        else:
            raise UserError(_("Unknown period: %s", period))
        days = (last_day - first_day).days + 1
        start = self._omni_utc(tz, first_day)
        end = self._omni_utc(tz, last_day + timedelta(days=1))
        bucket = "hour" if period == "today" else "week" if days > WEEKLY_AFTER_DAYS else "day"
        return {"first_day": first_day, "last_day": last_day, "start": start, "end": end,
                "prev_start": start - (end - start), "bucket": bucket}

    @staticmethod
    def _omni_utc(tz, day):
        """Local midnight of ``day`` as a naive UTC datetime."""
        local = tz.localize(datetime.combine(day, time()))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    @staticmethod
    def _omni_between(field, start, end):
        return [(field, ">=", fields.Datetime.to_string(start)),
                (field, "<", fields.Datetime.to_string(end))]

    @api.model
    def _omni_base_domain(self, channel_id=None, operator_id=None):
        """What every number counts: requests of conversations that count at
        all (the test chat's do not), of one channel or of one person (who
        answered or closed them) when asked."""
        domain = []
        queue = self.env["omnichannel.conversation"]._omni_queue_domain()
        if queue:
            domain.append(("conversation_id", "any", queue))
        if channel_id:
            domain.append(("channel_id", "=", channel_id))
        if operator_id:
            domain += ["|", ("responder_id", "=", operator_id), ("closed_by", "=", operator_id)]
        return domain

    # -- numbers --------------------------------------------------------------

    @api.model
    def _omni_median(self, ids, expr):
        """The median of ``expr`` (a key of MEDIAN_EXPRESSIONS) over the
        requests ``ids``, in whole seconds; None without any."""
        sql = MEDIAN_EXPRESSIONS[expr]
        if not ids:
            return None
        self.env.flush_all()
        self.env.cr.execute(
            f"SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY {sql}) "
            f"FROM omnichannel_episode WHERE id = ANY(%s) AND {sql} IS NOT NULL",
            [list(ids)])
        value = self.env.cr.fetchone()[0]
        return None if value is None else int(round(value))

    @api.model
    def _omni_buckets(self, bounds):
        """The hours, days or weeks of the period as (key, start, end), the
        bounds in naive UTC."""
        tz = self._omni_tz()
        buckets = []
        if bounds["bucket"] == "hour":
            # real hours, counted in UTC: the day the clocks go back has 25 of
            # them (02:00 twice, told apart by the offset in the key), the day
            # they go forward 23
            start = bounds["start"]
            while start < bounds["end"]:
                local = pytz.utc.localize(start).astimezone(tz)
                buckets.append((local.strftime("%Y-%m-%dT%H%z"), start, start + timedelta(hours=1)))
                start += timedelta(hours=1)
        else:
            step = 7 if bounds["bucket"] == "week" else 1
            day = bounds["first_day"]
            if step == 7:
                day -= timedelta(days=day.weekday())  # weeks start on Monday
            while day <= bounds["last_day"]:
                buckets.append((day.isoformat(),
                                max(self._omni_utc(tz, day), bounds["start"]),
                                min(self._omni_utc(tz, day + timedelta(days=step)), bounds["end"])))
                day += timedelta(days=step)
        return buckets

    @api.model
    def _omni_series(self, requests, responded, base, answered, buckets):
        """Per bucket: the new requests and the median time to a person's
        first reply over those a person answered (None without any)."""
        starts = [start for _key, start, _end in buckets]
        counts = [0] * len(buckets)
        times = [[] for _bucket in buckets]
        for request in requests:
            counts[bisect_right(starts, request.started_at) - 1] += 1
        for request in responded:
            times[bisect_right(starts, request.started_at) - 1].append(request.first_response_seconds)
        return [{
            "key": key,
            "value": count,
            "domain": base + self._omni_between("started_at", start, end),
            "first_response": int(round(median_of(seconds))) if seconds else None,
            "answered_domain": answered + self._omni_between("started_at", start, end),
        } for (key, start, end), count, seconds in zip(buckets, counts, times)]

    @api.model
    def _omni_messages(self, buckets, channel_id=None, operator_id=None):
        """Per bucket: the messages customers wrote and the ones that reached
        them. Notes and replies that have not gone out are neither. With an
        operator, the messages of the conversations assigned to them."""
        Message = self.env["omnichannel.message"]
        domain = [("is_internal", "=", False)]
        queue = self.env["omnichannel.conversation"]._omni_queue_domain()
        if queue:
            domain.append(("conversation_id", "any", queue))
        if channel_id:
            domain.append(("channel_id", "=", channel_id))
        if operator_id:
            domain.append(("conversation_id.operator_id", "=", operator_id))
        self.env.flush_all()
        # a busy Inbox has too many messages to load: counted in the database,
        # over the same search as the list behind a column
        found = Message._search(domain + self._omni_moved(buckets[0][1], buckets[-1][2]))
        self.env.cr.execute(SQL(
            "SELECT width_bucket(CASE direction WHEN 'inbound' THEN received_at ELSE sent_at END,"
            " %s::timestamp[]), direction, count(*)"
            " FROM omnichannel_message WHERE id IN %s GROUP BY 1, 2",
            [start for _key, start, _end in buckets], found.subselect()))
        counts = {(bucket - 1, direction): count for bucket, direction, count in self.env.cr.fetchall()}
        return [{
            "key": key,
            "inbound": counts.get((index, "inbound"), 0),
            "outbound": counts.get((index, "outbound"), 0),
            "domain": domain + self._omni_moved(start, end),
        } for index, (key, start, end) in enumerate(buckets)]

    @api.model
    def _omni_moved(self, start, end):
        """The messages that arrived or went out between two moments: the
        times requests are counted by, so the two charts agree."""
        arrived = [("direction", "=", "inbound")] + self._omni_between("received_at", start, end)
        left = ([("direction", "=", "outbound"), ("state", "in", ["sent", "delivered", "read"])]
                + self._omni_between("sent_at", start, end))
        return ["|"] + ["&"] * (len(arrived) - 1) + arrived + ["&"] * (len(left) - 1) + left

    @api.model
    def _omni_channels(self, requests, responded, started):
        """Requests per channel, most first, with each channel's median first
        response."""
        rows = []
        for channel, group in self._omni_group(requests, "channel_id"):
            answered = responded & group
            rows.append({
                "id": channel.id, "name": channel.display_name, "value": len(group),
                "first_response": self._omni_median(answered.ids, "first_response_seconds"),
                "domain": started + [("channel_id", "=", channel.id)],
            })
        return rows

    @api.model
    def _omni_operators(self, requests, responded, resolved, started, closed,
                        bot_alone, bot_only, with_bot=True):
        """One row per person who answered first or closed in the period,
        then the bot's: the requests it answered alone."""
        by_responder = dict(self._omni_group(responded, "responder_id", key=True))
        by_closer = dict(self._omni_group(resolved, "closed_by", key=True))
        users = self.env["res.users"].browse(set(by_responder) | set(by_closer)).exists()
        rows = []
        for user in users.sorted(lambda u: (-len(by_responder.get(u.id, [])), u.name or "")):
            answered = by_responder.get(user.id, self.env["omnichannel.episode"])
            closed_by = by_closer.get(user.id, self.env["omnichannel.episode"])
            rows.append({
                "id": user.id, "name": user.name, "requests": len(answered),
                "first_response": self._omni_median(answered.ids, "first_response_seconds"),
                "closed": len(closed_by),
                "resolution": self._omni_median(closed_by.ids, "resolution_seconds"),
                "domain": started + [("responder_id", "=", user.id)],
            })
        if with_bot and bot_alone:
            rows.append({
                "id": False, "name": _("Bot"), "requests": len(bot_alone),
                "first_response": self._omni_median(bot_alone.ids, "first_reply_seconds"),
                "closed": None, "resolution": None,
                "domain": started + bot_only,
            })
        return rows

    @api.model
    def _omni_topics(self, requests, resolved, started, closed):
        """What the requests are about: their conversations' tags; without
        any, why the closed ones were closed; without either, nothing."""
        tagged = defaultdict(lambda: self.env["omnichannel.episode"])
        for episode in requests:
            for tag in episode.conversation_id.tag_ids:
                tagged[tag] |= episode
        if tagged:
            ranked = sorted(tagged.items(), key=lambda item: (-len(item[1]), item[0].name))
            rows = [{"name": tag.display_name, "value": len(group),
                     "domain": started + [("conversation_id.tag_ids", "in", [tag.id])]}
                    for tag, group in ranked[:TOPICS_SHOWN]]
            shown = [tag.id for tag, _group in ranked[:TOPICS_SHOWN]]
            other = requests.filtered(lambda e: e.conversation_id.tag_ids
                                      and not set(e.conversation_id.tag_ids.ids) & set(shown))
            if other:
                rows.append(self._omni_other_row(other, started + [
                    ("conversation_id.tag_ids", "!=", False),
                    ("conversation_id.tag_ids", "not in", shown)]))
            return {"kind": "tags", "rows": rows}
        reasons = sorted(self._omni_group(resolved.filtered("close_reason_id"), "close_reason_id"),
                         key=lambda item: (-len(item[1]), item[0].display_name))
        if reasons:
            rows = [{"name": reason.display_name, "value": len(group),
                     "domain": closed + [("close_reason_id", "=", reason.id)]}
                    for reason, group in reasons[:TOPICS_SHOWN]]
            other = [episode for _reason, group in reasons[TOPICS_SHOWN:] for episode in group]
            if other:
                shown = [reason.id for reason, _group in reasons[:TOPICS_SHOWN]]
                rows.append(self._omni_other_row(other, closed + [
                    ("close_reason_id", "!=", False), ("close_reason_id", "not in", shown)]))
            return {"kind": "reasons", "rows": rows}
        return {"kind": None, "rows": []}

    @staticmethod
    def _omni_other_row(requests, domain):
        """Everything past the topics shown, as one row."""
        return {"name": _("Other"), "value": len(requests), "domain": domain}

    @staticmethod
    def _omni_group(records, field, key=False):
        """``records`` grouped by a many2one ``field`` (empty values left out),
        largest group first; keyed by id when ``key``."""
        groups = defaultdict(lambda: records.browse())
        for record in records:
            if record[field]:
                groups[record[field]] |= record
        items = sorted(groups.items(), key=lambda item: -len(item[1]))
        return [(value.id, group) for value, group in items] if key else items

    @api.model
    def _omni_waiting(self, channel_id=None, operator_id=None):
        """Open conversations with customer messages nobody has answered yet,
        and how long the oldest of those messages has waited, in seconds."""
        Conversation = self.env["omnichannel.conversation"]
        domain = Conversation._omni_queue_domain() + [("state", "in", ["new", "open"])]
        if channel_id:
            domain.append(("channel_id", "=", channel_id))
        if operator_id:
            domain.append(("operator_id", "=", operator_id))
        candidates = Conversation.search(domain)
        oldest = {}
        if candidates:
            self.env.flush_all()
            self.env.cr.execute("""
                SELECT m.conversation_id, min(COALESCE(m.received_at, m.create_date))
                  FROM omnichannel_message m
                 WHERE m.conversation_id = ANY(%s) AND m.direction = 'inbound'
                   AND NOT EXISTS (
                       SELECT 1 FROM omnichannel_message o
                        WHERE o.conversation_id = m.conversation_id
                          AND o.direction = 'outbound' AND o.is_internal IS NOT TRUE
                          AND o.not_an_answer IS NOT TRUE
                          AND o.state IN ('sent', 'delivered', 'read')
                          AND (o.id > m.id OR (o.scheduled_at IS NOT NULL AND o.sent_at > m.create_date)))
              GROUP BY m.conversation_id
            """, [candidates.ids])
            oldest = dict(self.env.cr.fetchall())
        now = fields.Datetime.now()
        return {
            "value": len(oldest),
            "longest": int((now - min(oldest.values())).total_seconds()) if oldest else None,
            "domain": [("id", "in", sorted(oldest))],
        }

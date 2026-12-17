import json

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestFormWebhook(HttpCase):
    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create({
            "name": "Site", "channel_id": self.env.ref("ewin_omnichannel_webform.channel_webform").id,
            "form_website": "https://example.com"})

    def url(self, uuid=None):
        return f"/omnichannel/webhook/form/{uuid or self.account.webhook_uuid}"

    def post(self, body, key="", uuid=None, **headers):
        """The body as JSON with the key in the header; ``key=None`` sends none."""
        if key == "":
            key = self.account.form_key
        if key is not None:
            headers["Authorization"] = (b"Bearer " + key) if isinstance(key, bytes) else f"Bearer {key}"
        data = body if isinstance(body, (str, bytes)) else json.dumps(body)
        return self.url_open(self.url(uuid), data=data, headers={"Content-Type": "application/json", **headers})

    def messages(self):
        return self.env["omnichannel.message"].search([("account_id", "=", self.account.id)])

    def events(self):
        return self.env["omnichannel.event"].search([("account_id", "=", self.account.id)])

    def refused(self, response, code, error):
        self.assertEqual((response.status_code, response.json()), (code, {"ok": False, "error": error}))
        self.assertFalse(self.messages())
        self.assertFalse(self.events())

    def test_a_request_becomes_a_conversation(self):
        res = self.post({"name": "Anna", "email": "Anna@mail.com", "message": "Hi <b>there</b>", "Budget": "5000"})
        self.assertEqual((res.status_code, res.json()), (200, {"ok": True}))
        message = self.messages()
        self.assertEqual(message.conversation_id.name, "Anna")
        self.assertEqual(message.conversation_id.identity_id.external_id, "anna@mail.com")
        self.assertIn("Hi &lt;b&gt;there&lt;/b&gt;", message.body)
        self.assertIn("Budget: 5000", message.body)
        self.assertFalse(message.conversation_id.partner_id)  # bots must not fill the contacts
        self.assertEqual(message.conversation_id.identity_id.email, "anna@mail.com")

    def test_strangers_all_get_the_same_answer(self):
        answers = {(r.status_code, r.text) for r in (
            self.post({"email": "a@b.co"}, key="wrong"), self.post({"email": "a@b.co"}, key=None),
            self.post({"email": "a@b.co"}, key="кл\u00fcч".encode()), self.post({"email": "a@b.co"}, uuid="0" * 32),
            self.post("not json", key="wrong"))}
        self.assertEqual(len(answers), 1)
        self.refused(self.post({"email": "a@b.co"}, key="wrong"), 401, "unauthorized")

    def test_a_connection_that_is_off_takes_nothing(self):
        self.account.state = "disabled"
        self.refused(self.post({"email": "a@b.co"}), 401, "unauthorized")
        self.account.write({"state": "connected", "active": False})
        self.refused(self.post({"email": "a@b.co"}), 401, "unauthorized")

    def test_a_connection_of_another_channel_has_no_such_address(self):
        box = self.env["omnichannel.account"].create({
            "name": "Box", "channel_id": self.env.ref("ewin_omnichannel_email.channel_email").id,
            "email_address": "box@us.com", "form_key": "k" * 40})
        self.assertEqual(self.post({"email": "a@b.co"}, key="k" * 40, uuid=box.webhook_uuid).status_code, 401)

    def test_a_connection_being_set_up_takes_requests(self):
        self.assertEqual(self.account.state, "draft")
        self.assertEqual(self.post({"email": "a@b.co"}).status_code, 200)

    def test_the_same_request_twice_is_one_message(self):
        for expected in ({"ok": True}, {"ok": True, "duplicate": True}):
            self.assertEqual(self.post({"request_id": "17", "email": "a@b.co", "message": "Hi"}).json(), expected)
        self.assertEqual(len(self.messages()), 1)

    def test_the_61st_request_of_an_hour_is_refused(self):
        self.account.form_hourly_limit = 2
        answers = [self.post({"email": f"a{i}@b.co"}) for i in range(4)]
        self.assertEqual([r.status_code for r in answers], [200, 200, 429, 429])
        self.assertEqual(answers[-1].headers["Retry-After"], "600")
        self.assertEqual(answers[-1].json(), {"ok": False, "error": "too_many_requests"})
        self.assertEqual(self.env["omnichannel.error.log"].search_count(
            [("account_id", "=", self.account.id), ("category", "=", "rate_limit")]), 1)
        self.assertEqual(self.post({"email": "a0@b.co"}).json(), {"ok": True, "duplicate": True})

    def test_no_limit(self):
        self.account.form_hourly_limit = 0
        self.assertEqual({self.post({"email": f"a{i}@b.co"}).status_code for i in range(3)}, {200})

    def test_a_website_builder_sends_a_form_with_the_key_in_the_address(self):
        res = self.url_open(
            f"{self.url()}?key={self.account.form_key}",
            data=[("Name", "Anna"), ("Email", "anna@mail.com"), ("topic[]", "AI"), ("topic[]", "Odoo")])
        self.assertEqual((res.status_code, res.json()), (200, {"ok": True}))
        self.assertIn("topic[]: AI, Odoo", self.messages().body)
        stored = json.dumps(self.events().payload) + json.dumps(self.account.form_last_request)
        self.assertNotIn(self.account.form_key, stored + (self.messages().body or ""))

    def test_a_key_among_the_fields_is_not_stored(self):
        self.post({"email": "a@b.co", "message": "Hi", "key": self.account.form_key, "COOKIES": "session=1"})
        stored = json.dumps(self.events().payload) + json.dumps(self.account.form_last_request) + self.messages().body
        self.assertNotIn(self.account.form_key, stored)
        self.assertNotIn("session=1", stored)

    def test_a_file_stays_on_the_website(self):
        res = self.url_open(
            self.url(), data={"email": "a@b.co"}, files={"brief": ("brief.pdf", b"%PDF", "application/pdf")},
            headers={"Authorization": f"Bearer {self.account.form_key}"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("File: brief.pdf (stayed on the website)", self.messages().body)
        self.assertFalse(self.messages().attachment_ids)

    def test_fifty_fields_at_most(self):
        self.assertEqual(self.post({f"f{i}": "x" for i in range(50)}).status_code, 200)
        self.account.webhook_uuid = "1" * 32
        self.messages().unlink()
        self.events().unlink()
        self.refused(self.post({f"f{i}": "x" for i in range(51)}), 400, "too_many_fields")

    def test_a_body_that_cannot_be_read(self):
        for body in ("not json", "[1, 2]", '"text"', b"\xff\xfe"):
            self.refused(self.post(body), 400, "bad_request")

    def test_a_body_nested_without_end(self):
        for depth in (500, 20000):
            body = '{"email": "a@b.co", "x": %s1%s}' % ("[" * depth, "]" * depth)
            self.assertIn(self.post(body).status_code, (200, 400), depth)
            body = '{"email": "a@b.co", "x": %s1%s}' % ('{"y":' * (depth // 4), "}" * (depth // 4))
            self.assertIn(self.post(body).status_code, (200, 400), depth)

    def test_a_request_without_a_contact_and_a_text(self):
        for body in ({}, {"name": "Anna"}, {"_wpnonce": "1", "formid": "f"}, {"message": "  "}):
            self.refused(self.post(body), 400, "empty")

    @mute_logger("odoo.http", "werkzeug")
    def test_a_big_body_is_refused(self):
        res = self.post({"email": "a@b.co", "message": "x" * 70000})
        self.assertEqual(res.status_code, 413)
        self.assertFalse(self.messages())

    def test_the_trial_request_of_a_builder_leaves_nothing(self):
        res = self.url_open(f"{self.url()}?key={self.account.form_key}", data={"test": "test"})
        self.assertEqual((res.status_code, res.json()), (200, {"ok": True}))
        self.assertFalse(self.messages())
        self.assertFalse(self.events())

    def test_characters_the_database_cannot_hold(self):
        res = self.post('{"email": "a@b.co", "message": "one\\u0000two \\ud800", "no\\u0000te": "x"}')
        self.assertEqual(res.status_code, 200)
        self.assertIn("onetwo", self.messages().body)

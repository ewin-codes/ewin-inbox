from odoo.tests.common import BaseCase, tagged

from odoo.addons.ewin_omnichannel_webform.tools.fields import flatten, host, recognize


@tagged("post_install", "-at_install")
class TestFormFields(BaseCase):
    """Which field of somebody's form is the name, the email, the message."""

    def test_known_names_in_any_case_and_language(self):
        got = recognize([("Your-Email", " Anna@Mail.COM "), ("Имя", "Анна"), ("Телефон", "+34 600"),
                         ("Comments", "Hi")], {})
        self.assertEqual((got["email"], got["name"], got["phone"], got["message"]),
                         ("anna@mail.com", "Анна", "+34 600", "Hi"))
        self.assertEqual(got["extra"], [])

    def test_every_language_of_the_module_is_known(self):
        for name in ("email", "Correo electrónico", "Courriel", "E-Mail-Adresse", "E-mail", "Почта", "Електронна пошта"):
            self.assertEqual(recognize([(name, "a@b.co"), ("x", "c@d.co")], {})["email"], "a@b.co", name)

    def test_the_only_address_is_the_email(self):
        self.assertEqual(recognize([("field-7", "a@b.co"), ("x", "text")], {})["email"], "a@b.co")

    def test_two_unnamed_addresses_are_not_guessed(self):
        self.assertEqual(recognize([("f1", "a@b.co"), ("f2", "c@d.co")], {})["email"], "")

    def test_the_choice_beats_the_name(self):
        got = recognize([("email", "a@b.co"), ("f2", "c@d.co")], {"email": "f2"})
        self.assertEqual(got["email"], "c@d.co")
        self.assertEqual(got["extra"], [("email", "a@b.co")])

    def test_an_address_with_a_line_break_is_not_an_email(self):
        got = recognize([("email", "a@b.co\nBcc: x@y.z")], {})
        self.assertEqual(got["email"], "")
        self.assertEqual(got["extra"], [("email", "a@b.co\nBcc: x@y.z")])

    def test_several_addresses_or_a_long_one_are_not_an_email(self):
        for value in ("a@b.co, c@d.co", "Anna <a@b.co>", "a" * 250 + "@b.co", "a@b"):
            self.assertEqual(recognize([("email", value)], {})["email"], "", value)

    def test_the_rest_keeps_its_order_and_service_fields_go(self):
        got = recognize([("Budget", "5000"), ("_wpnonce", "1"), ("COOKIES", "c"), ("formid", "f"), ("key", "secret"),
                         ("cf-turnstile-response", "t"), ("g-recaptcha-response", "g"), ("Topic", "AI"),
                         ("tranid", "467:8")], {})
        self.assertEqual(got["extra"], [("Budget", "5000"), ("Topic", "AI")])
        self.assertEqual(got["request_id"], "467:8")

    def test_the_second_field_of_a_role_is_kept(self):
        got = recognize([("phone", "1"), ("tel", "2")], {})
        self.assertEqual((got["phone"], got["extra"]), ("1", [("tel", "2")]))

    def test_a_first_and_a_last_name_make_the_name(self):
        self.assertEqual(recognize([("last_name", "Ray"), ("first_name", "Ann")], {})["name"], "Ann Ray")
        got = recognize([("name", "Ann Ray"), ("last_name", "Ray")], {})
        self.assertEqual((got["name"], got["extra"]), ("Ann Ray", [("last_name", "Ray")]))

    def test_control_characters_and_length(self):
        got = recognize([("name", "Ann\r\nRay\x00"), ("message", "one\ntwo\x00"), ("phone", "1" * 90),
                         ("Note", "x" * 30000)], {})
        self.assertEqual((got["name"], got["message"]), ("Ann Ray", "one\ntwo"))
        self.assertEqual(len(got["phone"]), 50)
        self.assertEqual(len(got["extra"][0][1]), 20000)

    def test_the_language_and_the_page(self):
        got = recognize([("lang", "es"), ("page", "https://example.com/contact")], {})
        self.assertEqual((got["lang"], got["page"]), ("es", "https://example.com/contact"))

    def test_nothing_gives_every_key_empty(self):
        self.assertEqual(recognize([], {}), {
            "email": "", "name": "", "phone": "", "message": "", "lang": "", "page": "", "request_id": "", "extra": []})

    def test_lists_and_nested_objects_are_kept(self):
        self.assertEqual(flatten({"topic": ["a", "b"], "data": {"Size": 3}, "x": None}),
                         [("topic", "a, b"), ("Size", "3")])

    def test_yes_and_no_are_words_and_empty_goes(self):
        self.assertEqual(flatten({"agree": True, "news": False, "zero": 0, "empty": " ", "none": []}),
                         [("agree", "yes"), ("news", "no"), ("zero", "0")])

    def test_objects_inside_a_list_and_deep_ones(self):
        self.assertEqual(flatten({"items": [{"sku": "A"}, {"sku": "B"}]}), [("sku", "A"), ("sku", "B")])
        self.assertEqual(flatten({"a": {"b": {"c": "3"}}}), [("c", "3")])
        self.assertEqual(flatten({"a": {"b": {"c": {"d": "4"}}}}), [("c", '{"d": "4"}')])

    def test_lists_inside_lists_lose_nothing(self):
        self.assertEqual(flatten({"matrix": [[1, 2], [3, [4]]], "answers": [["Size", "L"], {"Colour": "red"}]}),
                         [("matrix", "1, 2, 3, 4"), ("answers", "Size, L"), ("Colour", "red")])
        self.assertEqual(flatten({"ok": ["x", {"deep": {"deeper": {"deepest": "here"}}}]}),
                         [("ok", "x"), ("deeper", '{"deepest": "here"}')])

    def test_the_host_of_an_address(self):
        for address, expected in (("https://Example.com/x", "example.com"), ("example.com", "example.com"),
                                  (" http://shop.example.com:8080/a?b=c ", "shop.example.com"), ("", ""),
                                  ("not an address", ""), (False, "")):
            self.assertEqual(host(address), expected, address)

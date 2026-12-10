import io
import re
from pathlib import Path

import polib

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.translate import trans_export

LANGS = ("es", "fr", "de", "pt_BR", "ru", "uk")
# placeholders and tags a translation must keep (their order may change)
MARKS = re.compile(r"%\([A-Za-z_][A-Za-z0-9_]*\)[sdfr]|%[sdfr]|%%|\{[A-Za-z0-9_]*\}|</?[A-Za-z][^>]*?/?>")
# in markup a "&" must open an entity, or the view stops parsing
BARE_AMP = re.compile(r"&(?![a-z]+;|#\d+;)")


def is_module_description(entry):
    """Odoo 20 exports the description of a module too: that is the long
    README-like text of the Apps page, kept in English on purpose."""
    return bool(entry.occurrences) and all(
        name.startswith("model:ir.module.module,description:") for name, _line in entry.occurrences)


def marks(text):
    return sorted(re.sub(r"\s+", " ", m) for m in MARKS.findall(text))


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """The Inbox speaks the six languages it ships, every string of it.

    A string added without its template and translations fails here, as does a
    translation that lost a placeholder (Odoo would fail formatting it).
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        home = Path(get_module_path("ewin_omnichannel_core")).parent
        installed = cls.env["ir.module.module"].search([("state", "=", "installed")]).mapped("name")
        cls.modules = sorted(name for name in installed
                             if name.startswith("ewin_omnichannel_")
                             and get_module_path(name) and Path(get_module_path(name)).parent == home)

    def _i18n(self, module):
        return Path(get_module_path(module)) / "i18n"

    def _template(self, module):
        return polib.pofile(str(self._i18n(module) / f"{module}.pot"))

    def test_every_module_ships_the_six_languages(self):
        for module in self.modules:
            for lang in LANGS:
                self.assertTrue((self._i18n(module) / f"{lang}.po").is_file(), f"{module}: no {lang}.po")

    def test_the_template_lists_every_string_of_the_code(self):
        for module in self.modules:
            buffer = io.BytesIO()
            trans_export(False, [module], buffer, "po", self.env)
            exported = {entry.msgid for entry in polib.pofile(buffer.getvalue().decode())
                        if entry.msgid and not is_module_description(entry)}
            listed = {entry.msgid for entry in self._template(module) if entry.msgid}
            self.assertFalse(exported - listed, f"{module}: strings missing from {module}.pot, export it again")

    def test_every_string_is_translated_and_keeps_its_placeholders(self):
        for module in self.modules:
            wanted = [entry.msgid for entry in self._template(module) if entry.msgid]
            for lang in LANGS:
                po = {entry.msgid: entry.msgstr for entry in polib.pofile(str(self._i18n(module) / f"{lang}.po"))}
                for msgid in wanted:
                    msgstr = po.get(msgid)
                    self.assertTrue(msgstr, f"{module} {lang}: not translated: {msgid[:60]!r}")
                    self.assertEqual(marks(msgstr), marks(msgid),
                                     f"{module} {lang}: placeholders differ in {msgid[:60]!r}")
                    if "<" in msgid:
                        self.assertFalse(BARE_AMP.search(msgstr),
                                         f"{module} {lang}: a bare & in markup {msgid[:60]!r}")

"""The language of a customer, as a messenger or a website names it: "es", "es-MX", "pt_BR"."""

from babel import Locale, UnknownLocaleError

from odoo.tools.misc import babel_locale_parse
from odoo.tools.translate import code_translations


def _base(code):
    return (code or "").replace("-", "_").split("_")[0].strip().lower()


def languages(code, known):
    """The ones of ``known`` that a visitor's "es", "es-MX" or "pt_BR" may mean, the exact one first."""
    base = _base(code)
    same = [lang for lang in known if base and lang.lower().split("_")[0].split("@")[0] == base]
    return sorted(same, key=lambda lang: lang.lower() != code.replace("-", "_").lower())


def language_name(code, reader):
    """The name of the language for somebody who reads ``reader``; what is no language code stays as it came."""
    try:
        name = Locale.parse(_base(code)).get_language_name(babel_locale_parse(reader).language)
    except (UnknownLocaleError, ValueError):
        name = None
    return f"{name[0].upper()}{name[1:]}" if name else code or False


def language_short(code):
    """The code alone, as the header shows it: "ES" for "es-MX"; False for what is no language code."""
    base = _base(code)
    try:
        Locale.parse(base)
    except (UnknownLocaleError, ValueError):
        return False
    return base.upper()


def translated(env, module, source, code):
    """(``source`` in the customer's language, that language), whether Odoo has the language switched on or not;
    (None, None) when nobody knows the language or ``module`` has no translation into it."""
    known = env["res.lang"].sudo().with_context(active_test=False).search([]).mapped("code")
    if _base(code) == "en":
        exact = code.replace("-", "_")
        return source, exact if exact in known else "en_US"
    for lang in languages(code, known):
        text = code_translations.get_python_translations(module, lang).get(source)
        if text:
            return text, lang
    return None, None

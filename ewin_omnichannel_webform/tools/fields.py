"""How a request of somebody's website form is read. Plain Python, no Odoo environment."""

import json
import re
from urllib.parse import urlsplit

from .field_names import ROLES, SERVICE_NAMES

MAX_DEPTH = 3
MAX_EMAIL = 254
MAX_TEXT = 20000
ONE_LINE = {"name": 200, "first_name": 200, "last_name": 200, "phone": 50, "lang": 20, "page": 2000, "request_id": 200}

EMAIL = re.compile(r"[^\s@<>,;:\"()]+@[^\s@<>,;:\"()]+\.[^\s@<>,;:\"()]+")
HOST = re.compile(r"[^\s/@]+\.[^\s/@.]+|localhost")

ROLE_OF_NAME = {name: role for role, names in ROLES.items() for name in names}


def squeeze(name):
    """A field name as it is compared: "Your-Email", "your_email" and "youremail[]" are one name."""
    return re.sub(r"[\s\-_\[\]]+", "", name).casefold()


def clean(value):
    """Text the database can hold: PostgreSQL takes no NUL, UTF-8 no half of a surrogate pair."""
    return str(value).replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def _text(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    return clean(value).strip()


def _items(value):
    """What a value holds, with the lists inside lists opened."""
    result, queue = [], [value]
    while queue:
        item = queue.pop()
        if isinstance(item, (list, tuple)):
            queue.extend(reversed(item))
        elif item is not None and item != {}:
            result.append(item)
    return result


def flatten(data, depth=1):
    """The fields of a request as (name, value) pairs in their order: a list is one line, an object gives its own
    fields, one that lies too deep is written as it came. Only what is empty goes."""
    result = []
    for name, value in data.items():
        items = _items(value)
        inner = [item for item in items if isinstance(item, dict) and depth < MAX_DEPTH]
        line = ", ".join(filter(None, (
            _text(json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else item)
            for item in items if not isinstance(item, dict) or depth >= MAX_DEPTH)))
        if line:
            result.append((clean(name), line))
        for item in inner:
            result += flatten(item, depth + 1)
    return result


def host(address):
    """The host of a website address, "" when it is not one."""
    address = (address or "").strip()
    if "://" not in address:
        address = f"https://{address}"
    try:
        found = (urlsplit(address).hostname or "").lower()
    except ValueError:
        return ""
    return found if HOST.fullmatch(found) else ""


def _email(value):
    value = value.strip()
    return value.lower() if len(value) <= MAX_EMAIL and EMAIL.fullmatch(value) else ""


def recognize(fields, chosen):
    """Who wrote and what, out of the (name, value) pairs of a form.

    ``chosen`` names the field of a role when the usual names do not tell it: {"email": "field-7"}. Whatever is
    not recognized stays in ``extra`` under its own name, so nothing the customer typed is lost.
    """
    result = dict.fromkeys(("email", "name", "phone", "message", "lang", "page", "request_id",
                            "first_name", "last_name"), "")
    chosen = {squeeze(name): role for role, name in chosen.items() if name}
    taken = set(chosen.values())
    extra = []
    for name, value in fields:
        value = clean(value).strip()
        squeezed = squeeze(name)
        role = chosen.get(squeezed)
        if not role:
            if name.startswith("_") or squeezed in SERVICE_NAMES:
                continue
            role = ROLE_OF_NAME.get(squeezed)
            if role in taken:
                role = None
        if not value:
            continue
        if role and not result[role]:
            if role == "email":
                found = _email(value)
            elif role == "message":
                found = value[:MAX_TEXT]
            else:
                found = re.sub(r"\s+", " ", value)[:ONE_LINE[role]]
            if found:
                result[role] = found
                continue
        extra.append((name, value[:MAX_TEXT]))
    if not result["email"]:
        addresses = [pair for pair in extra if _email(pair[1])]
        if len(addresses) == 1:
            result["email"] = _email(addresses[0][1])
            extra.remove(addresses[0])
    first, last = result.pop("first_name"), result.pop("last_name")
    if result["name"]:
        extra += [(label, value) for label, value in (("first_name", first), ("last_name", last)) if value]
    else:
        result["name"] = " ".join(filter(None, (first, last)))[:ONE_LINE["name"]]
    return {**result, "extra": extra}


def languages(code, known):
    """The ones of ``known`` that a visitor's "es", "es-MX" or "pt_BR" may mean, the exact one first."""
    code = (code or "").replace("-", "_").lower()
    base = code.split("_")[0]
    same = [lang for lang in known if base and lang.lower().split("_")[0].split("@")[0] == base]
    return sorted(same, key=lambda lang: lang.lower() != code)

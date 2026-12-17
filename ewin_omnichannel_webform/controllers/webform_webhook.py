import json
import logging

from odoo import http
from odoo.http import request

from odoo.addons.ewin_omnichannel_core.tools.security import secret_equals

from ..tools.field_names import SERVICE_NAMES
from ..tools.fields import clean, flatten, squeeze

_logger = logging.getLogger(__name__)

MAX_BODY = 64 * 1024
MAX_FIELDS = 50
RETRY_AFTER = 600
FORM_TYPES = ("application/x-www-form-urlencoded", "multipart/form-data")


class FormWebhookController(http.Controller):

    @http.route(
        "/omnichannel/webhook/form/<string:account_uuid>",
        type="http", auth="public", csrf=False, methods=["POST"],
        save_session=False, max_content_length=MAX_BODY)
    def form_webhook(self, account_uuid, **kwargs):
        account = request.env["omnichannel.account"].sudo().search([
            ("webhook_uuid", "=", account_uuid),
            ("channel_code", "=", "webform"),
        ], limit=1)
        # an unknown address, a connection that is off and a wrong key are one answer: it tells a stranger nothing
        if not account or account.state == "disabled" or not secret_equals(self._key(), account.form_key or ""):
            return self._error(401, "unauthorized")
        payload = self._payload()
        if payload is None:
            return self._error(400, "bad_request")
        fields = payload["fields"]
        if len(fields) > MAX_FIELDS:
            return self._error(400, "too_many_fields")
        if not payload["files"] and [squeeze(name) for name, _value in fields] == ["test"]:
            return self._answer()  # a website builder tries the address before it saves it
        connector = request.env["omnichannel.connector.webform"].sudo()
        if connector.is_empty(account, payload):
            return self._error(400, "empty")
        if connector.is_repeat(account, payload):
            return self._answer(duplicate=True)
        if connector.request_limit_reached(account):
            return self._error(429, "too_many_requests", {"Retry-After": str(RETRY_AFTER)})
        # Processed at once, as in the other channels; a failure goes to the queue and the website is told the
        # request arrived: it did.
        try:
            connector.parse_webhook(account, payload)
        except Exception:  # noqa: BLE001 - never lose the request; queue instead
            _logger.exception("Processing a form request failed (acct %s); queuing for retry", account.id)
            request.env.cr.rollback()
            request.env["omnichannel.job"].sudo().enqueue(
                model="omnichannel.connector.webform",
                method="parse_webhook_job",
                args={"account_id": account.id, "payload": payload},
                company_id=account.company_id.id)
        return self._answer()

    def _key(self):
        """The key of the request: the header, or the address for builders that cannot set one."""
        scheme, _space, key = (request.httprequest.headers.get("Authorization") or "").partition(" ")
        if scheme.lower() == "bearer" and key.strip():
            return key.strip()
        return request.httprequest.args.get("key") or ""

    def _payload(self):
        """The fields and the names of the files, None when the body cannot be read. What a form sends for itself
        (a key, cookies, captcha tokens) stops here and is stored nowhere."""
        httprequest = request.httprequest
        if httprequest.mimetype in FORM_TYPES:
            data = {name: httprequest.form.getlist(name) for name in httprequest.form}
            files = [clean(upload.filename) for _name, upload in httprequest.files.items(multi=True) if upload.filename]
        else:
            try:
                data = json.loads(httprequest.get_data() or b"{}")
            except (ValueError, RecursionError):
                return None
            if not isinstance(data, dict):
                return None
            files = []
        try:
            fields = [[name, value] for name, value in flatten(data) if squeeze(name) not in SERVICE_NAMES]
        except RecursionError:
            return None
        return {"fields": fields, "files": files}

    def _answer(self, **extra):
        return request.make_json_response({"ok": True, **extra})

    def _error(self, status, error, headers=None):
        return request.make_json_response({"ok": False, "error": error}, status=status, headers=headers)

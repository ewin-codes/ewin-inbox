from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Requests for the conversations so far, and the menu named Statistics.

    Statistics count requests ("the customer wrote, the question was closed"),
    which this version starts recording. Every conversation a customer has
    written in gets the one request its own clocks describe: when the customer
    first wrote, when a person first answered, whether the bot did, and how it
    was closed.

    The Reporting menu is now Statistics. An upgrade keeps the translations a
    database already has, so the old word would stay in every other language;
    dropping them lets the translations loaded right after this script name it
    anew.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.episode"]._omni_backfill()
    menu = env.ref("ewin_omnichannel_core.menu_omni_reporting", raise_if_not_found=False)
    if menu:
        cr.execute(
            "UPDATE ir_ui_menu SET name = jsonb_build_object('en_US', name->>'en_US') WHERE id = %s",
            [menu.id],
        )
    # the default pre-migrate gave Website's column for this upgrade's views
    cr.execute(
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_name = 'ir_ui_view' AND column_name = 'visibility'")
    if cr.fetchone():
        cr.execute("ALTER TABLE ir_ui_view ALTER COLUMN visibility DROP DEFAULT")

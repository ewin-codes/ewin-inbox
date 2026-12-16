def migrate(cr, version):
    """Take away the default pre-migrate gave Website's column for this
    upgrade's views."""
    cr.execute(
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_name = 'ir_ui_view' AND column_name = 'visibility'")
    if cr.fetchone():
        cr.execute("ALTER TABLE ir_ui_view ALTER COLUMN visibility DROP DEFAULT")

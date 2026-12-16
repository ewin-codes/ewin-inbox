def migrate(cr, version):
    """Let this upgrade add its views when Website is installed.

    Website makes a view's ``visibility`` required, with its default kept in
    Python. An upgrade loads this module before Website, so the new views of
    the Telegram test would be written without it and break the NOT NULL. The column
    gets the same default in the database until post-migrate takes it away.
    """
    cr.execute(
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_name = 'ir_ui_view' AND column_name = 'visibility'")
    if cr.fetchone():
        cr.execute("ALTER TABLE ir_ui_view ALTER COLUMN visibility SET DEFAULT 'public'")

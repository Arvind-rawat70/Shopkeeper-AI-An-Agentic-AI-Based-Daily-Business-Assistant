"""Translate common MySQL failures into safe, actionable UI guidance."""


def database_error_guidance(exc: Exception) -> str:
    """Return a user-safe next step without exposing connection details."""
    original = getattr(exc, "orig", exc)
    args = getattr(original, "args", ())
    code = args[0] if args and isinstance(args[0], int) else None

    if code in {1044, 1045}:
        return (
            "The database rejected the configured login. Check DB_USER and DB_PASSWORD, "
            "and confirm that this user has access to the selected database."
        )
    if code in {1142, 1143}:
        return (
            "The database login succeeded, but it lacks permission to read a required "
            "table. Grant this DB_USER SELECT access to the shop tables."
        )
    if code == 1049:
        return (
            "The database server was reached, but the selected database does not exist "
            "on that server. Check DB_NAME and confirm it matches the schema on DB_HOST."
        )
    if code == 1146:
        return (
            "The database was reached, but a required table is missing. Confirm DB_NAME "
            "points to the initialized shop schema and that its tables have been created."
        )
    if code == 1054:
        return (
            "The database table schema does not match this app's query. Check that the "
            "deployed database has the current products and sales columns."
        )
    if code in {2002, 2003, 2005, 2006, 2013, 2055}:
        return (
            "The app could not reach or keep a connection to the database server. Check "
            "DB_HOST, DB_PORT, provider network allowlists, and server availability."
        )
    if code == 2026:
        return (
            "The database TLS connection failed. Check the provider's TLS requirements "
            "and the app's DB_SSL setting."
        )
    guidance = (
        "The database request failed. Check DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, "
        "DB_NAME, DB_SSL, and the database user's access to the required tables. "
    )
    if code is not None:
        return f"{guidance} MySQL error code: {code}. Share this code (not credentials) for diagnosis."
    return f"{guidance} Driver error type: {original.__class__.__name__}. Share this type (not credentials) for diagnosis."
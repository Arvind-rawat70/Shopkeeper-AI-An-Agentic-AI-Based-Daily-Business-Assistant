from backend.database.error_diagnostics import database_error_guidance


class FakeDatabaseError(Exception):
    def __init__(self, code, message="simulated database error"):
        super().__init__(message)
        self.orig = Exception(code, message)


def test_unknown_database_error_points_to_database_name():
    message = database_error_guidance(FakeDatabaseError(1049))

    assert "DB_NAME" in message
    assert "does not exist" in message


def test_access_denied_error_points_to_credentials_and_permissions():
    message = database_error_guidance(FakeDatabaseError(1045))

    assert "DB_USER" in message
    assert "DB_PASSWORD" in message
    assert "access" in message


def test_missing_table_error_points_to_schema_initialization():
    message = database_error_guidance(FakeDatabaseError(1146))

    assert "table is missing" in message
    assert "initialized" in message


def test_network_error_points_to_host_port_and_allowlist():
    message = database_error_guidance(FakeDatabaseError(2003))

    assert "DB_HOST" in message
    assert "DB_PORT" in message
    assert "allowlists" in message


def test_select_permission_error_points_to_table_grants():
    message = database_error_guidance(FakeDatabaseError(1142))

    assert "lacks permission" in message
    assert "SELECT" in message


def test_unclassified_mysql_error_includes_safe_numeric_code():
    message = database_error_guidance(FakeDatabaseError(1040))

    assert "MySQL error code: 1040" in message
    assert "simulated database error" not in message


def test_unknown_database_error_does_not_echo_driver_message():
    message = database_error_guidance(FakeDatabaseError(1049, "sensitive server detail"))

    assert "sensitive server detail" not in message
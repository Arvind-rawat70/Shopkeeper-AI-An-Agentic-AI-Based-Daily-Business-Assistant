import importlib.util
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "test_db.py"
SPEC = importlib.util.spec_from_file_location("test_db_script", MODULE_PATH)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_parse_db_host_and_port_from_env_value():
    host, port = module._normalize_db_host_port("localhost:3306", None)
    assert host == "localhost"
    assert port == 3306

    host, port = module._normalize_db_host_port("db.example.com", "5432")
    assert host == "db.example.com"
    assert port == 5432

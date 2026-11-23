from exports.storage import write_json
from exports.users import export_users


def test_write_creates_file(tmp_path):
    target = tmp_path / "out.json"
    write_json(target, {"a": 1})
    assert target.exists()


def test_export_mentions_users(tmp_path):
    target = tmp_path / "users.json"
    export_users(target, ["Ada"])
    assert "users" in target.read_text(encoding="utf-8")

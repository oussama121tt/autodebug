import json

from exports.users import export_users


def test_export_is_valid_json(tmp_path):
    target = tmp_path / "users.json"
    export_users(target, ["Ada", "Bob"])
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["count"] == 2
    assert payload["users"] == ["Ada", "Bob"]

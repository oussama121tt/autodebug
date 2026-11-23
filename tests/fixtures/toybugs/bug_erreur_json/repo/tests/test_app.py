import json

from configy.app import start
from configy.load import load


def test_valid_config_loaded(tmp_path):
    path = tmp_path / "ok.json"
    path.write_text(json.dumps({"port": 9000}), encoding="utf-8")
    assert load(path) == {"port": 9000}


def test_start_uses_port(tmp_path):
    path = tmp_path / "ok.json"
    path.write_text(json.dumps({"port": 9000}), encoding="utf-8")
    assert start(path) == "port=9000"

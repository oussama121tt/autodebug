import pytest
from configy.app import start
from configy.errors import ConfigError


def test_invalid_json_raises_config_error(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"port": 9000,}', encoding="utf-8")
    with pytest.raises(ConfigError):
        start(path)

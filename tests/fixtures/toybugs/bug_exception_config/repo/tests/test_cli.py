from confy.cli import show
from confy.loader import value


def test_value_from_section():
    assert value({"sections": {"network": {"timeout": 10}}}, "network", "timeout") == 10


def test_show_reads_timeout():
    assert show({"sections": {"network": {"timeout": 10}}}) == "timeout=10"

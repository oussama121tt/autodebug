from grepx.cli import report
from grepx.engine import scan


def test_scan_single_hit():
    assert scan(["a", "b"], "b")


def test_report_single_hit():
    assert report(["a", "b"], "b") == "2"

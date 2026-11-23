from statsdash.cards import success_rate


def test_no_attempt_yet():
    assert success_rate(0, 0) == 0

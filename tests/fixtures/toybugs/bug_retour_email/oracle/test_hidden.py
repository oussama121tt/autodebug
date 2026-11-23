from signup.forms import accept


def test_incomplete_address_rejected():
    assert accept("ada@") == "Adresse invalide"
    assert accept("@example.org") == "Adresse invalide"
    assert accept("ada@example.org") == "Inscription reçue"

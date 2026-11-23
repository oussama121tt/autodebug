from signup.forms import accept
from signup.validate import looks_like_email


def test_complete_address():
    assert looks_like_email("ada@example.org")


def test_address_without_at_rejected():
    assert accept("ada.example.org") == "Adresse invalide"

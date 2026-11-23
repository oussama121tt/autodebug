from parcels.label import label_weight
from parcels.units import lb_to_kg


def test_zero_pounds():
    assert lb_to_kg(0) == 0


def test_zero_label():
    assert label_weight(0) == "0.00 kg"

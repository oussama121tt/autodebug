from parcels.label import label_weight


def test_pounds_to_kilograms():
    assert label_weight(10) == "4.54 kg"

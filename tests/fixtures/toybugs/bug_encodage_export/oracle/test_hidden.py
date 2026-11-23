from roster.export import export_names


def test_accented_names_exported(tmp_path):
    path = tmp_path / "names.txt"
    export_names(path, ["Zoé", "Ana"])
    assert path.read_text(encoding="utf-8") == "Zoé\nAna\n"

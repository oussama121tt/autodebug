from roster.export import export_names
from roster.io_utils import open_text


def test_open_text_roundtrip(tmp_path):
    path = tmp_path / "names.txt"
    with open_text(path, "w") as handle:
        handle.write("Ada")
    assert path.read_text(encoding="utf-8") == "Ada"


def test_export_ascii_names(tmp_path):
    path = tmp_path / "names.txt"
    export_names(path, ["Ada", "Bob"])
    assert path.read_text(encoding="utf-8") == "Ada\nBob\n"

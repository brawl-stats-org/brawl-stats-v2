import gzip
import json

from reference.fetch.history import History
from reference.fetch.schema import column_changes


def test_column_changes(tmp_path):
    local = tmp_path / "t.json"
    local.write_text(json.dumps({"metadata": {"types": {"A": "int", "B": "str", "C": "int"}}}))
    payload = {"metadata": {"types": {"A": "str", "C": "int", "D": "bool"}}}
    assert column_changes(local, payload) == "+D -B ~A int->str"


def test_column_changes_without_types_on_either_side_is_empty(tmp_path):
    """A table without metadata (or a file not written yet) has no schema to compare."""
    typed = {"metadata": {"types": {"A": "int"}}}
    local = tmp_path / "t.json"
    assert column_changes(local, typed) == ""
    local.write_text(json.dumps({"data": {}}))
    assert column_changes(local, typed) == ""
    local.write_text(json.dumps(typed))
    assert column_changes(local, {"data": {}}) == ""


def test_archives_are_byte_identical_for_identical_data(tmp_path):
    """The gzip header holds no timestamp: the same bytes archive to the same file."""
    History(tmp_path, "run1").archive("a.json", b"data")
    archive = (tmp_path / "run1" / "a.json.gz").read_bytes()
    assert archive[4:8] == b"\0\0\0\0"  # gzip MTIME field


def test_history_archives_then_indexes(tmp_path):
    history = History(tmp_path, "run1")
    assert history.needs_archive("csv/a.json", changed=False)
    history.archive("csv/a.json", b"data")

    index = json.loads((tmp_path / "index.json").read_text())
    assert index["runs"] == [{"run": "run1", "generatedAt": [], "files": ["csv/a.json"]}]
    assert gzip.decompress((tmp_path / "run1" / "csv/a.json.gz").read_bytes()) == b"data"
    assert not History(tmp_path, "run2").needs_archive("csv/a.json", changed=False)

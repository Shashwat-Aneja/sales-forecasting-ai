import io

import pytest
import forecast as m


def test_fragmented_groups(tmp_path):
    path = tmp_path / "batch.csv"
    path.write_text("a,b\nZ,1\nZ,2\nZ,1\n")
    with pytest.raises(ValueError, match="data row 3"):
        m._read_csv_input(path, grouped_by=["a", "b"])
    assert m.main([str(path), "--grouped-by", "a", "--grouped-by", "b"]) == 1
    assert len(m._read_csv_input(path, grouped_by=["a"])) == 3


def test_unordered_groups():
    data = m._read_csv_input(io.StringIO("a,b\nZ,1\nZ,1\nA,1\n"), column_map={"a": "key"}, grouped_by=["key"])
    assert len(data) == 3


def test_missing_key():
    with pytest.raises(ValueError, match="Grouping"):
        m._read_csv_input(io.StringIO("a,b\n,2\n"), grouped_by=["a"])

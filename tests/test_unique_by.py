import io

import pytest
import forecast as m


def test_composite_key_after_mapping(tmp_path):
    path = tmp_path / "feed.csv"
    path.write_text("a,b\n1,x\n1,y\n")
    assert len(m._read_csv_input(path, column_map={"a": "id"}, unique_by=["id", "b"])) == 2
    with pytest.raises(ValueError, match="duplicate key"):
        m._read_csv_input(path, unique_by=["a"])
    assert m.main([str(path), "--unique-by", "a"]) == 1


@pytest.mark.parametrize("cell", [" ", "NA", ""])
def test_missing_key(cell):
    with pytest.raises(ValueError, match="nonblank"):
        m._read_csv_input(io.StringIO(f"a,b\n1,{cell}\n"), unique_by=["b"])


def test_missing_or_invalid_columns():
    with pytest.raises(ValueError, match="present"):
        m._read_csv_input(io.StringIO("a,b\n1,x\n"), unique_by=["c"])
    with pytest.raises(ValueError, match="unique_by"):
        m._read_csv_input("missing.csv", unique_by=["a", "a"])

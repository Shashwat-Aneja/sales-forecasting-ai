import io

import pytest
import forecast as m


def test_resets_and_ties():
    data = m._read_csv_input(io.StringIO("a,b,c\nZ,2,4\nZ,2,4\nA,1,0\n"), grouped_by=["a"],
                    column_map={"b": "seq"}, within_group_order=["seq", "c"])
    assert len(data) == 3


def test_secondary_inversion(tmp_path):
    path = tmp_path / "groups.csv"
    path.write_text("a,b,c\nA,1,3\nA,1,2\n")
    with pytest.raises(ValueError, match="data row 2"):
        m._read_csv_input(path, grouped_by=["a"], within_group_order=["b", "c"])
    assert m.main([str(path), "--grouped-by", "a", "--within-group-order", "c"]) == 1


def test_group_required():
    with pytest.raises(ValueError, match="requires grouped_by"):
        m._read_csv_input("missing.csv", within_group_order=["b"])

import io

import pytest
import forecast as m


def test_composite_reset(tmp_path):
    path = tmp_path / "groups.csv"
    path.write_text("a,b\nA,1\nA,1\nA,2\nA,2\n")
    assert len(m._read_csv_input(path, grouped_by=["a","b"], max_group_rows=2)) == 4
    with pytest.raises(ValueError, match="data row 3"):
        m._read_csv_input(path, grouped_by=["a"], max_group_rows=2)
    assert m.main([str(path), "--grouped-by", "a", "--max-group-rows", "2"]) == 1


@pytest.mark.parametrize("bad", [True, 0, -1, 1.5])
def test_invalid_size(bad):
    with pytest.raises(ValueError, match="positive integer"):
        m._read_csv_input("missing.csv", grouped_by=["a"], max_group_rows=bad)


def test_key_required():
    with pytest.raises(ValueError, match="requires grouped_by"):
        m._read_csv_input("missing.csv", max_group_rows=2)

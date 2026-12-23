import pytest
import forecast as m


def test_composite_order(tmp_path):
    path = tmp_path / "samples.csv"
    path.write_text("group,n\na,2\na,10\na,10\nb,1\n")
    frame = m._read_csv_input(path, column_map={"n": "seq"}, sorted_by=["group", "seq"])
    assert frame["seq"].tolist() == [2, 10, 10, 1]
    with pytest.raises(ValueError, match="out of order"):
        m._read_csv_input(path, sorted_by=["n"])
    assert m.main([str(path), "--sorted-by", "n"]) == 1


@pytest.mark.parametrize("key", ["missing", "b"])
def test_unusable_key(tmp_path, key):
    path = tmp_path / "samples.csv"
    path.write_text("a,b\n1,\n")
    with pytest.raises(ValueError, match="Sort columns"):
        m._read_csv_input(path, sorted_by=[key])

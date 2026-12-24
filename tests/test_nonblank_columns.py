import pytest
import forecast as m


@pytest.mark.parametrize("cell", ["", "NA", "   "])
def test_blank_required_cell(tmp_path, cell):
    path = tmp_path / "batch.csv"
    path.write_text(f"a,b\n1,{cell}\n")
    with pytest.raises(ValueError, match="missing or blank"):
        m._read_csv_input(path, nonblank_columns=["b"])
    assert m.main([str(path), "--nonblank-column", "b"]) == 1


def test_mapped_nonunique_values(tmp_path):
    path = tmp_path / "batch.csv"
    path.write_text("a,b\n0,NA\n0,NA\n")
    result = m._read_csv_input(path, column_map={"a": "id"}, keep_na_text=True, nonblank_columns=["id", "b"])
    assert result["id"].tolist() == [0, 0]
    with pytest.raises(ValueError, match="Nonblank columns"):
        m._read_csv_input(path, nonblank_columns=["missing"])

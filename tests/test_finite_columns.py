import io

import pytest
import forecast as m


@pytest.mark.parametrize("bad", ["inf", "-inf", "NaN", "True", "1e999", "oops", " "])
def test_bad_value(bad):
    with pytest.raises(ValueError, match="finite"):
        m._read_csv_input(io.StringIO(f"a,b\n{bad},0\n"), finite_columns=["a"])


def test_mapping_preserves_text(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n001,inf\n")
    data = m._read_csv_input(path, column_map={"a": "value"}, finite_columns=["value"], text_columns=["value"])
    assert data["value"][0] == "001"
    assert m.main([str(path), "--finite-column", "b"]) == 1

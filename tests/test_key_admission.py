import pytest
import forecast as m


@pytest.mark.parametrize("kwargs", [{}, {"input_columns": ["a"]}, {"column_map": {"a": "id"}}])
def test_absent_key_before_conversion(tmp_path, monkeypatch, kwargs):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n1,2\n")
    key = "b" if "input_columns" in kwargs else "a" if "column_map" in kwargs else "missing"
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("parsed invalid schema"))
    with pytest.raises(ValueError, match="key columns"):
        m._read_csv_input(path, unique_by=[key], **kwargs)

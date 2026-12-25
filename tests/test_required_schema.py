import pytest
import forecast as m


@pytest.mark.parametrize("kwargs", [{}, {"input_columns": ["a"]}, {"column_map": {"a": "id"}}])
def test_required_field_before_conversion(tmp_path, monkeypatch, kwargs):
    path = tmp_path / "batch.csv"
    path.write_text("a,b\n1,2\n")
    key = "b" if "input_columns" in kwargs else "a" if "column_map" in kwargs else "missing"
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("unexpected conversion"))
    with pytest.raises(ValueError, match="Nonblank columns"):
        m._read_csv_input(path, nonblank_columns=[key], **kwargs)

import pytest
import forecast as m


@pytest.mark.parametrize("kwargs", [{}, {"input_columns": ["a"]}, {"column_map": {"a": "id"}}])
def test_missing_order_field(tmp_path, monkeypatch, kwargs):
    path = tmp_path / "batch.csv"
    path.write_text("a,b\n1,2\n")
    key = "b" if "input_columns" in kwargs else "a" if "column_map" in kwargs else "missing"
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("unexpected conversion"))
    with pytest.raises(ValueError, match="Sort columns"):
        m._read_csv_input(path, sorted_by=[key], **kwargs)

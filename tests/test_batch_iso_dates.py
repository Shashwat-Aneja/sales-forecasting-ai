import io

import pytest
import forecast as m


@pytest.mark.parametrize("bad", ["2023-02-29", "2024-04-31", "20240101", "2024-W12-1", "2024-01-01T00:00", " 2024-01-01"])
def test_invalid_date(bad):
    with pytest.raises(ValueError, match="data row 2"):
        m._read_csv_input(io.StringIO(f"a,b\n2024-01-01,1\n{bad},2\n"), iso_dates=["a"])


def test_leap_day_and_cli(tmp_path):
    path = tmp_path / "dates.csv"
    path.write_text("a,b\n2024-02-29,1\n")
    data = m._read_csv_input(path, column_map={"a": "due"}, iso_dates=["due"])
    assert data["due"][0] == "2024-02-29"
    assert m.main([str(path), "--iso-date", "b"]) == 1

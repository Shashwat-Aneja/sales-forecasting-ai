import pytest
import forecast as m


def test_overlapping_rules_scan_once(tmp_path, monkeypatch):
    path = tmp_path / "feed.csv"
    path.write_text("key,n\na,1\nb,2\n")
    original = m.pd.Series.isna
    calls = []

    def count(series):
        if series.name == "key":
            calls.append(series.name)
        return original(series)

    monkeypatch.setattr(m.pd.Series, "isna", count)
    result = m._read_csv_input(path, nonblank_columns=["key"], unique_by=["key"], sorted_by=["key", "n"])
    assert len(result) == 2
    assert calls == ["key"]


@pytest.mark.parametrize("value", [" ", "NA", ""])
def test_extra_sort_field_still_checked(tmp_path, value):
    path = tmp_path / "feed.csv"
    path.write_text(f"key,n\na,1\nb,{value}\n")
    with pytest.raises(ValueError, match="Sort columns"):
        m._read_csv_input(path, nonblank_columns=["key"], unique_by=["key"], sorted_by=["key", "n"])

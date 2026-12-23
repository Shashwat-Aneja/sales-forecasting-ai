import pytest
import forecast as m


def test_preserve_identifiers(tmp_path):
    path = tmp_path / "feed.csv"
    path.write_text("code,value\n001,3\n1,4\n")
    frame = m._read_csv_input(path, column_map={"code": "id"}, text_columns=["id"], unique_by=["id"])
    assert frame["id"].tolist() == ["001", "1"]
    assert frame["value"].tolist() == [3, 4]
    with pytest.raises(ValueError, match="Text columns"):
        m._read_csv_input(path, text_columns=["code"], input_columns=["value"])


def test_text_na_policy(tmp_path):
    path = tmp_path / "feed.csv"
    path.write_text("code,value\nNA,2\n")
    assert m._read_csv_input(path, text_columns=["code"], keep_na_text=True)["code"].iloc[0] == "NA"
    assert m._read_csv_input(path, text_columns=["code"])["code"].isna().all()

def test_conflicting_converter(tmp_path):
    path = tmp_path / "feed.csv"
    path.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="conflict"):
        m._read_csv_input(path, text_columns=["a"], converters={"a": int})

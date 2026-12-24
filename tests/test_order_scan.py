import pytest
import forecast as m


def test_first_inversion_without_index(tmp_path, monkeypatch):
    path = tmp_path / "feed.csv"
    path.write_text("a,b\nx,4\nx,4\ny,2\ny,1\n")
    monkeypatch.setattr(m.pd.MultiIndex, "from_frame", lambda *a, **kw: pytest.fail("index allocation"))
    with pytest.raises(ValueError, match="out of order at data row 4"):
        m._read_csv_input(path, sorted_by=["a", "b"])


@pytest.mark.parametrize("body", ["", "a,1\n", "a,1\na,1\nb,0\n"])
def test_short_and_tied_inputs(tmp_path, body):
    path = tmp_path / "feed.csv"
    path.write_text("a,b\n" + body)
    assert len(m._read_csv_input(path, sorted_by=["a", "b"])) == body.count("\n")

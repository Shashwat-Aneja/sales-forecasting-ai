import io

import pytest
import forecast as m


def test_required_names_are_raw_and_independent_of_output_projection():
    required = [" id ", "amount"]
    result = m._read_csv_input(io.StringIO("amount,extra, id \n1,2,3\n"), required_columns=required,
                      strip_headers=True, input_columns=["id"], column_map={"id": "ref"})
    assert result.columns.tolist() == ["ref"]
    assert required == [" id ", "amount"]


@pytest.mark.parametrize("kind", ["text", "binary"])
def test_missing_column_precedes_bad_body_and_rewinds(kind):
    raw = 'a,b\n"unfinished'
    stream = io.StringIO(raw) if kind == "text" else io.BytesIO(raw.encode())
    with pytest.raises(ValueError, match="missing required"):
        m._read_csv_input(stream, required_columns=["c"], expected_columns=["a", "b"])
    assert stream.tell() == 0


@pytest.mark.parametrize("value", [[], [" "], ["a", "a"], ["a", 2], "a", ["a\x00"]])
def test_invalid_required_names_before_open(value):
    with pytest.raises(ValueError, match="required_columns"):
        m._read_csv_input("missing.csv", required_columns=value)


def test_cli_forwards_each_required_column(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("missing column"))
    assert m.main([str(path), "--require-column", "c", "--require-column", "a"]) == 1

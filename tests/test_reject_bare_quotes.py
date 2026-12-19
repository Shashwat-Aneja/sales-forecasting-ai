import io

import pytest
import forecast as m


@pytest.mark.parametrize("quote", [chr(34), chr(39)])
def test_bad_quote_reports_location_without_content(quote, monkeypatch):
    source = io.StringIO("a,b\n1,2\n3,private" + quote + "value\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("invalid field"))
    with pytest.raises(ValueError, match="record 2, field 2") as err:
        m._read_csv_input(source, quotechar=quote, reject_bare_quotes=True)
    assert "private" not in str(err.value)
    assert source.tell() == 0


def test_escaped_doubled_and_space_prefixed_quotes():
    data = 'a,b\n "x""y",1\nx\\"y,2\n'
    frame = m._read_csv_input(io.StringIO(data), skip_initial_space=True, escapechar=chr(92),
                     reject_bare_quotes=True)
    assert frame["a"].tolist() == ['x"y', 'x"y']


def test_default_and_split_blocks():
    assert m._read_csv_input(io.StringIO('a,b\nx"y,2')).iloc[0, 0] == 'x"y'
    with pytest.raises(ValueError, match="Bare quote"):
        m._validate_record_width(["x", '"y,2'], ["a", "b"], None, reject_bare_quotes=True)


@pytest.mark.parametrize("value", [1, 0, "yes", None])
def test_bad_type_precedes_open(value):
    with pytest.raises(ValueError, match="reject_bare_quotes"):
        m._read_csv_input("missing.csv", reject_bare_quotes=value)


def test_cli_rejects_bare_quote(tmp_path, monkeypatch):
    path = tmp_path / "source.csv"
    path.write_text('a,b\nx"y,2')
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("invalid field"))
    assert m.main([str(path), "--reject-bare-quotes"]) == 1

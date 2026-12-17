import io

import pytest
import forecast as m


@pytest.mark.parametrize("ending", ["\n", "\r", "\r\n"])
@pytest.mark.parametrize("escaped", [True, False])
def test_embedded_breaks_are_rejected_before_pandas(ending, escaped, monkeypatch):
    body = "x" + chr(92) + ending + "y,2" if escaped else '"x' + ending + 'y",2'
    stream = io.StringIO("a,b\r\n1,2\r\n" + body)
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("multiline body"))
    with pytest.raises(ValueError, match="record 2 spans multiple lines"):
        m._read_csv_input(stream, escapechar=chr(92), single_line_records=True)
    assert stream.tell() == 0


@pytest.mark.parametrize("ending", ["\n", "\r", "\r\n"])
def test_normal_separators_are_allowed(ending):
    raw = ending.join(["a,b", '"x,y",2', "1,3", ""])
    assert len(m._read_csv_input(io.StringIO(raw), single_line_records=True)) == 2


def test_split_crlf_and_cross_block_quote_state():
    m._validate_record_width(["a,b\r", "\nc,d\r", "\n"], ["a", "b"], None, single_line_records=True)
    with pytest.raises(ValueError, match="record 1 spans"):
        m._validate_record_width(['"x', '\ny",2'], ["a", "b"], None, single_line_records=True)
    assert m._read_csv_input(io.StringIO('a,b\n"x\ny",2')).iloc[0, 0] == "x\ny"


@pytest.mark.parametrize("value", [0, 1, None, "yes"])
def test_invalid_mode_precedes_open(value):
    with pytest.raises(ValueError, match="single_line_records"):
        m._read_csv_input("missing.csv", single_line_records=value)


def test_cli_rejects_embedded_break(tmp_path, monkeypatch):
    path = tmp_path / "source.csv"
    path.write_text('a,b\n"x\ny",2\n')
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("multiline body"))
    assert m.main([str(path), "--single-line-records"]) == 1

from io import StringIO

import pytest
import forecast as m


@pytest.mark.parametrize("prefix", ["\u00a0", "\u2003", "\v", "\f", " \u00a0 "])
def test_non_parser_whitespace_cannot_hide_a_false_header(prefix, monkeypatch):
    stream = StringIO(prefix + "\na,b\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("invalid header reached pandas"))
    with pytest.raises(ValueError, match="whitespace|expected ordered"):
        m._read_csv_input(stream, expected_columns=["a", "b"])
    assert stream.tell() == 0
    with pytest.raises(ValueError, match="whitespace"):
        m._read_csv_input(stream)


def test_space_tab_and_crlf_still_allow_a_real_header():
    frame = m._read_csv_input(StringIO(" \t\r\na,b\n1,2\n"), expected_columns=["a", "b"])
    assert frame.iloc[0].tolist() == [1, 2]

import io

import pytest
import forecast as m


@pytest.mark.parametrize("newline", ["\n", "\r", "\r\n"])
def test_multiline_header_rewinds(newline):
    stream = io.StringIO('"first' + newline + 'name",id\nA,1\n')
    with pytest.raises(ValueError, match="one physical line"):
        m._read_csv_input(stream, single_line_header=True)
    assert stream.tell() == 0


def test_escaped_header_newline():
    stream = io.StringIO("a" + chr(92) + "\nb,c\n1,2\n")
    with pytest.raises(ValueError, match="one physical line"):
        m._read_csv_input(stream, single_line_header=True, escapechar=chr(92))


def test_header_only_restriction(tmp_path):
    path = tmp_path / "feed.csv"
    path.write_bytes(b'\r\na,b\r\n1,"x\ny"\r\n')
    assert m._read_csv_input(path, single_line_header=True).iloc[0, 1] == "x\ny"
    path.write_text('"a\nb",c\n1,2\n')
    assert len(m._read_csv_input(path)) == 1
    assert m.main([str(path), "--single-line-header"]) == 1


def test_bad_option_before_open():
    with pytest.raises(ValueError, match="single_line_header"):
        m._read_csv_input("missing.csv", single_line_header=1)

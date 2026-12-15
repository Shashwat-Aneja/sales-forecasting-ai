import io

import pytest
import forecast as m


def test_overwide_row_stops_before_next_block():
    def blocks():
        yield "a,b,"
        pytest.fail("read past excess delimiter")
    with pytest.raises(ValueError, match="Source record 1 exceeds 2 fields"):
        m._validate_record_width(blocks(), ["a", "b"], None)


@pytest.mark.parametrize("tail, reason", [("private", "has 1 field"), ("private,2,3", "exceeds 2 fields")])
def test_diagnostics_count_logical_records_without_leaking_content(tail, reason):
    stream = io.StringIO('a,b\r\n\r\n"x\ny",2\r\n' + tail)
    with pytest.raises(ValueError, match="Source record 3 " + reason) as error:
        m._read_csv_input(stream)
    assert "private" not in str(error.value)
    assert stream.tell() == 0


def test_quoted_and_escaped_delimiters_are_not_extra_fields():
    frame = m._read_csv_input(io.StringIO('a,b\n"x,y",1\nx\\,y,2\n'), escapechar=chr(92))
    assert frame["a"].tolist() == ["x,y", "x,y"]

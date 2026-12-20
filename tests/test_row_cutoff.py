import io

import pytest
import forecast as m


@pytest.mark.parametrize("start", ['"', ' ', ',', 'x', chr(92)])
def test_excess_row_stops_before_another_read(start):
    def blocks():
        yield '"a\nb",2\r'
        yield "\n \t\r\n" + start + "x"
        pytest.fail("scanned the remainder of an excess row")

    with pytest.raises(ValueError, match="row limit"):
        m._validate_record_width(blocks(), ["a", "b"], 1)


def test_blank_tail_does_not_exceed_limit():
    source = io.StringIO("a,b\n1,2\r\n \t\n\t")
    assert len(m._read_csv_input(source, max_rows=1)) == 1


def test_tab_separator_is_data():
    with pytest.raises(ValueError, match="row limit"):
        m._read_csv_input(io.StringIO("a\tb\n1\t2\n\t\n"), delimiter="\t", max_rows=1)


def test_unclosed_excess_record_never_reaches_parser():
    source = io.StringIO('a,b\n1,2\n"unterminated')
    with pytest.raises(ValueError, match="row limit"):
        m._read_csv_input(source, max_rows=1)
    assert source.tell() == 0

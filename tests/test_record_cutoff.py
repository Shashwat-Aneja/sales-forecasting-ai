import io

import pytest
import forecast as m


@pytest.mark.parametrize("options", [{"max_records": 1}, {"expected_records": 1}])
@pytest.mark.parametrize("first", ['"', " ", "\n", "x", "\\"])
def test_first_excess_character_stops_reader(options, first):
    def blocks():
        yield '"x\ny",2\r'
        yield "\n" + first
        pytest.fail("read past the source budget")

    with pytest.raises(ValueError, match="record limit|record count"):
        m._validate_record_width(blocks(), ["a", "b"], None, **options)


def test_zero_manifest_allows_header_only_and_rejects_unclosed_extra_record():
    assert m._read_csv_input(io.StringIO("a,b\r\n"), expected_records=0).empty
    source = io.StringIO('a,b\n"unfinished')
    with pytest.raises(ValueError, match="expected record count"):
        m._read_csv_input(source, expected_records=0)
    assert source.tell() == 0


def test_exact_limit_accepts_split_crlf_without_phantom_record():
    m._validate_record_width(["a,b\r", "\n"], ["a", "b"], None, max_records=1, expected_records=1)

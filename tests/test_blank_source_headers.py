from io import StringIO, BytesIO
import pytest
from forecast import _read_csv_input

@pytest.mark.parametrize('header', ['a,', ',b', 'a,   ', 'a,""'])
@pytest.mark.parametrize('binary', [False, True])
def test_blank_source_headers_fail_before_pandas_name_generation(header,binary):
    text=header+'\n1,2\n'
    source=BytesIO(text.encode()) if binary else StringIO(text)
    with pytest.raises(ValueError,match='empty'): _read_csv_input(source)
    assert source.tell()==0 and not source.closed

def test_valid_nonempty_header_names_remain_literal():
    assert _read_csv_input(StringIO('a, b\n1,2\n')).columns.tolist()==['a',' b']

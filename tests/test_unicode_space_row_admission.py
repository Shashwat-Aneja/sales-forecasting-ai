from io import StringIO
import pytest
from forecast import _read_csv_input

@pytest.mark.parametrize('space',['\u00a0','\u2003','\u3000'])
def test_unicode_space_data_counts_before_malformed_tail(space):
    with pytest.raises(ValueError,match='row limit'):
        _read_csv_input(StringIO('label\n'+space+'\n'+space+'\n"unfinished'),max_rows=1)

def test_ascii_physical_blank_lines_do_not_consume_row_budget():
    frame=_read_csv_input(StringIO('label\n \t\nvalue\n'),max_rows=1)
    assert frame.label.tolist()==['value']

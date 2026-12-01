from io import StringIO, BytesIO
import pytest
from forecast import _read_csv_input

@pytest.mark.parametrize('raw',['a,b\n0,1,2\n','a,b\n1\n','a,b\n1,2\n3,4,5\n'])
@pytest.mark.parametrize('binary',[False,True])
def test_ragged_records_do_not_shift_columns_or_generate_implicit_index(raw,binary):
    source=BytesIO(raw.encode()) if binary else StringIO(raw)
    with pytest.raises(ValueError,match='same number'):_read_csv_input(source)
    assert source.tell()==0 and not source.closed

def test_quoted_delimiters_and_multiline_records_are_not_extra_fields():
    frame=_read_csv_input(StringIO('a,b\n"x,y","line1\nline2"\n\n'))
    assert frame.iloc[0].tolist()==['x,y','line1\nline2']

def test_row_budget_stops_structural_scan():
    with pytest.raises(ValueError,match='row limit'):_read_csv_input(StringIO('a,b\n1,2\n3,4\n"unterminated'),max_rows=1)

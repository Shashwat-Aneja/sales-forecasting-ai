from io import StringIO
import csv
import pytest
from forecast import _read_csv_input

def test_large_body_fields_are_accepted_without_mutating_global_csv_limit():
    limit=csv.field_size_limit()
    value='x'*200000
    frame=_read_csv_input(StringIO('label,value\n"'+value+'",2\n'))
    assert frame.iloc[0].tolist()==[value,2] and csv.field_size_limit()==limit

@pytest.mark.parametrize('value',['""','"   "'])
def test_quoted_empty_records_count_toward_budget_before_malformed_tail(value):
    with pytest.raises(ValueError,match='row limit'):_read_csv_input(StringIO('a\n'+value+'\n'+value+'\n"unterminated'),max_rows=1)

@pytest.mark.parametrize('ending',['\n','\r','\r\n'])
def test_physical_blanks_do_not_count_but_quoted_blanks_do(ending):
    raw=ending.join(['a','   ','','""','"   "'])+ending
    frame=_read_csv_input(StringIO(raw),max_rows=2)
    assert len(frame)==2

def test_quotes_inside_unquoted_fields_remain_literal():
    frame=_read_csv_input(StringIO('a,b\na"b,2\n'))
    assert frame.iloc[0,0]=='a"b'

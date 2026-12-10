from io import StringIO
import pytest
import forecast as m

@pytest.mark.parametrize('raw',['a\n\t\n','a\tb\n\t\t\n','a\tb\n\t\t'])
def test_tab_only_width_mismatch_fails_before_pandas(raw,monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('raw width must be admitted first'))
    stream=StringIO(raw)
    with pytest.raises(ValueError,match='same number'):m._read_csv_input(stream,delimiter='\t')
    assert stream.tell()==0 and not stream.closed

def test_valid_empty_tab_record_is_counted_in_row_budget():
    with pytest.raises(ValueError,match='row limit'):
        m._read_csv_input(StringIO('a\tb\n\t\n1\t2\n'),delimiter='\t',max_rows=1)

def test_valid_empty_tab_fields_and_plain_blank_lines_are_preserved():
    frame=m._read_csv_input(StringIO('a\tb\n  \n\t\n'),delimiter='\t',keep_na_text=True)
    assert frame.shape==(1,2) and frame.iloc[0].tolist()==['','']

def test_tab_only_header_is_not_discarded_as_blank():
    with pytest.raises(ValueError):m._read_csv_input(StringIO('\t\nx\ty\n1\t2\n'),delimiter='\t')

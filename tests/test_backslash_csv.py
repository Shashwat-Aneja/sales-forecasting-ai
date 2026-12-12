from io import StringIO
import pytest
import forecast as m
BS=chr(92)

def test_escaped_delimiters_in_headers_and_values_compose_with_projection():
    raw='a'+BS+',b,c\nx'+BS+',y,z\n'
    frame=m._read_csv_input(StringIO(raw),escapechar=BS,input_columns=['a,b'],column_map={'a,b':'value'})
    assert frame.value.tolist()==['x,y']

@pytest.mark.parametrize('raw,expected', [('a,b\n"x'+BS+'"y",z\n','x"y'),('a,b\nx'+BS+'\ny,z\n','x\ny'),('a,b\n'+BS+BS+',z\n',BS)])
def test_escapes_do_not_change_record_or_field_structure(raw,expected):
    frame=m._read_csv_input(StringIO(raw),escapechar=BS,max_rows=1)
    assert frame.a.tolist()==[expected]

def test_trailing_escape_fails_before_pandas_and_rewinds(monkeypatch):
    stream=StringIO('a,b\nx,z'+BS)
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('reject incomplete escape first'))
    with pytest.raises(ValueError,match='corrupt or incomplete'):m._read_csv_input(stream,escapechar=BS)
    assert stream.tell()==0 and not stream.closed

def test_raw_field_budgets_include_escape_syntax():
    raw='a,b\nx'+BS+',y,z\n'
    assert m._read_csv_input(StringIO(raw),escapechar=BS,max_field_chars=4).a.tolist()==['x,y']
    with pytest.raises(ValueError,match='field exceeds'):m._read_csv_input(StringIO(raw),escapechar=BS,max_field_chars=3)

def test_cli_forwards_escapes_to_actual_parser(tmp_path,monkeypatch):
    path=tmp_path/'input.csv';path.write_text('a,b\nx'+BS+',y,z\n')
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append(frame.a.tolist());return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    try:m.main([str(path),'--escapechar',BS])
    except SystemExit:pass
    assert seen==[['x,y']]

@pytest.mark.parametrize('escape',[True,1,'','xx',','])
def test_invalid_escape_policy_precedes_open(escape):
    with pytest.raises(ValueError,match='escapechar'):m._read_csv_input('missing.csv',escapechar=escape)

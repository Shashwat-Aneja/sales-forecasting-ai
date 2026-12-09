from io import StringIO
import pytest
import forecast as m

def test_projection_composes_with_raw_schema_transforms_and_aliases():
    raw=' LEFT ,RIGHT,EXTRA\n1,2,ignored\n'
    columns=['right','left']
    frame=m._read_csv_input(StringIO(raw),input_columns=columns,strip_headers=True,casefold_headers=True,expected_columns=[' LEFT ','RIGHT','EXTRA'],column_map={'left':'x','right':'y'})
    assert frame.columns.tolist()==['x','y'] and frame.iloc[0].tolist()==[1,2]
    assert columns==['right','left']

def test_projection_does_not_hide_malformed_unselected_fields(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('must validate entire source first'))
    with pytest.raises(ValueError,match='same number'):m._read_csv_input(StringIO('a,b,c\n1,2,3,4\n'),input_columns=['a'])

@pytest.mark.parametrize('columns',[[],['a','a'],[''],[None],'a',['a\x00']])
def test_bad_projection_precedes_open(columns):
    with pytest.raises(ValueError,match='input_columns'):m._read_csv_input('missing.csv',input_columns=columns)

def test_absent_projection_rejects_before_pandas(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('missing source column'))
    with pytest.raises(ValueError,match='not found'):m._read_csv_input(StringIO('a,b\n1,2\n'),input_columns=['missing'])

def test_cli_forwards_projection_to_real_reader(tmp_path,monkeypatch):
    path=tmp_path/'input.csv';path.write_text('a,b,c\n1,2,3\n')
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append(frame.columns.tolist());return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    try:m.main([str(path),'--input-column','a','--input-column','b'])
    except SystemExit:pass
    assert seen==[['a','b']]

@pytest.mark.parametrize('options',[{'header':0},{'header':None},{'header':0,'names':['b','a']},{'names':['b','a']}])
def test_projection_rejects_header_replacement_before_open(options,monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('must reject overrides first'))
    with pytest.raises(ValueError,match='header and names'):
        m._read_csv_input('missing.csv',input_columns=['a'],**options)

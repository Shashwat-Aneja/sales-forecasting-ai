from io import StringIO
import pytest
import forecast as m

def test_explicit_missing_tokens_preserve_other_literal_na_text_and_input_policy():
    tokens=['MISSING','not,available'];source=StringIO('label,value\nNA,1\nMISSING,2\n"not,available",3\nNULL,4\n')
    frame=m._read_csv_input(source,keep_na_text=True,na_values=tokens)
    assert frame['label'].iloc[0]=='NA' and frame['label'].iloc[3]=='NULL'
    assert frame['label'].iloc[1:3].isna().all() and frame['value'].tolist()==[1,2,3,4]
    assert tokens==['MISSING','not,available'] and not source.closed
    assert m._read_csv_input(StringIO('label\nMISSING\n')).iloc[0,0]=='MISSING'

@pytest.mark.parametrize('tokens',[[],[''] ,'MISSING',[None],['x'*257],['x\x00'],['x']*101])
def test_bad_missing_tokens_fail_before_open(tokens):
    with pytest.raises(ValueError,match='na_values'):m._read_csv_input('missing.csv',na_values=tokens)

def test_cli_forwards_missing_tokens_to_real_pandas(tmp_path,monkeypatch):
    path=tmp_path/'input.csv';path.write_text('a,b\nMISSING,2\n')
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append((kw.get('na_values'),bool(frame.iloc[:,0].isna().all())));return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    try:m.main([str(path),'--keep-na-text','--na-value','MISSING'])
    except SystemExit:pass
    assert seen==[(['MISSING'],True)]


def test_numeric_missing_tokens_follow_documented_pandas_matching():
    frame=m._read_csv_input(StringIO('value\n0\n0.0\n00\n1\n'),keep_na_text=True,na_values=['0'])
    assert frame['value'].iloc[:2].isna().all() and frame['value'].iloc[2]==0 and frame['value'].iloc[3]==1

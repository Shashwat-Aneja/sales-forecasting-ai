from io import StringIO
import pytest
import forecast as m

def test_literal_missing_tokens_are_preserved_only_when_requested():
    raw='label,value\nNA,1\nN/A,2\nNULL,3\n,4\n'
    frame=m._read_csv_input(StringIO(raw),keep_na_text=True,expected_columns=['label','value'],max_header_chars=12)
    assert frame['label'].tolist()==['NA','N/A','NULL','']
    assert frame['value'].tolist()==[1,2,3,4]
    default=m._read_csv_input(StringIO(raw))
    assert default['label'].isna().all()

@pytest.mark.parametrize('value',['false',0,None,[]])
def test_invalid_na_policy_fails_before_open(value):
    with pytest.raises(ValueError,match='keep_na_text'):m._read_csv_input('missing.csv',keep_na_text=value)

def test_cli_composes_zip_utf16_header_and_literal_na_policy(tmp_path,monkeypatch,capsys):
    import zipfile
    raw='a,b\nNA,2\n'.encode('utf-16');path=tmp_path/'supplier.bin'
    with zipfile.ZipFile(path,'w') as z:z.writestr('data.csv',raw)
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append((kw.get('keep_default_na'),frame.iloc[0,0]));return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    args=[str(path),'--encoding','utf-16','--input-compression','zip','--max-header-chars','4','--keep-na-text','--expect-column','a','--expect-column','b']
    try:m.main(args)
    except SystemExit:pass
    assert seen==[(False,'NA')]

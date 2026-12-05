from io import StringIO,BytesIO
import pytest
import forecast as m

@pytest.mark.parametrize('header',['b,a','a,b,c','a'])
@pytest.mark.parametrize('binary',[False,True])
def test_schema_mismatch_precedes_malformed_body_and_pandas(header,binary,monkeypatch):
    raw=header+'\n"unfinished';source=BytesIO(raw.encode()) if binary else StringIO(raw)
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('admit schema before pandas'))
    with pytest.raises(ValueError,match='expected ordered'):m._read_csv_input(source,expected_columns=['a','b'])
    assert source.tell()==0 and not source.closed

def test_schema_checks_raw_order_before_trimming_and_aliasing():
    expected=[' supplier ','value'];source=StringIO(' supplier ,value\n001,2\n')
    frame=m._read_csv_input(source,expected_columns=expected,strip_headers=True,column_map={'supplier':'id'})
    assert frame.columns.tolist()==['id','value'] and frame.iloc[0,1]==2
    assert expected==[' supplier ','value']

@pytest.mark.parametrize('columns',[[],['a','a'],[''],['a',1],'a,b',{'a','b'},['a\x00']])
def test_invalid_schema_fails_before_open(columns):
    with pytest.raises(ValueError,match='expected_columns'):m._read_csv_input('missing.csv',expected_columns=columns)

def test_url_schema_is_rejected_before_network(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no network'))
    with pytest.raises(ValueError,match='local path'):m._read_csv_input('https://example.invalid/input.csv',expected_columns=['a'])

def test_cli_composes_utf16_gzip_digest_and_schema_before_business_work(tmp_path,capsys,monkeypatch):
    import gzip,hashlib
    raw='a,b\n1,2\n'.encode('utf-16')
    path=tmp_path/'supplier.bin';path.write_bytes(gzip.compress(raw))
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('schema must reject before pandas'))
    args=[str(path),'--encoding','utf-16','--input-compression','gzip','--max-input-bytes',str(len(raw)),'--expect-input-sha256',hashlib.sha256(raw).hexdigest(),'--expect-column','b','--expect-column','a']
    try:
        status=m.main(args)
    except SystemExit as exc:
        status=exc.code
    assert status==1
    output=capsys.readouterr()
    assert 'expected ordered source columns' in output.out+output.err

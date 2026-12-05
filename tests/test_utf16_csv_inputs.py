from io import BytesIO,StringIO
import gzip,hashlib
import pytest
import forecast as m

@pytest.mark.parametrize('encoding',['utf-16','utf-16-le','utf-16-be'])
def test_utf16_binary_and_compressed_inputs_keep_header_and_digest_contract(tmp_path,encoding):
    raw='label,value\r\n"café\r\nitem",2\r\n'.encode(encoding)
    source=BytesIO(raw)
    frame=m._read_csv_input(source,encoding=encoding,expected_sha256=hashlib.sha256(raw).hexdigest(),max_bytes=len(raw))
    assert frame.columns.tolist()==['label','value'] and frame.iloc[0,0]=='café\r\nitem'
    assert not source.closed and source.tell()==0
    path=tmp_path/'input.gz';path.write_bytes(gzip.compress(raw))
    assert m._read_csv_input(path,encoding=encoding).iloc[0,1]==2
    with pytest.raises(ValueError,match='byte limit'):m._read_csv_input(BytesIO(raw),encoding=encoding,max_bytes=len(raw)-1)

@pytest.mark.parametrize('encoding',['utf-16','utf-16-le','utf-16-be'])
def test_utf16_text_snapshot_is_byte_equivalent_with_one_bom(encoding):
    text='a,b\n'+('é,2\n'*20000);raw=text.encode(encoding);source=StringIO(text)
    assert m._snapshot_csv_input(source,len(raw),encoding).getvalue()==raw
    assert source.tell()==0 and not source.closed

def test_utf16_duplicate_headers_reject_before_pandas(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('must reject before parsing'))
    source=BytesIO('a,a\n1,2\n'.encode('utf-16'))
    with pytest.raises(ValueError,match='unique|duplicate'):m._read_csv_input(source,encoding='utf-16')
    assert source.tell()==0 and not source.closed

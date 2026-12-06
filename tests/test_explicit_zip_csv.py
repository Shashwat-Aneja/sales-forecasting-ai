import hashlib,zipfile
from io import BytesIO
import pytest
import forecast as m

def archive(path,members):
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in members:z.writestr(name,data)

def test_extensionless_zip_admits_decompressed_digest_and_schema(tmp_path):
    path=tmp_path/'supplier.bin';raw='a,b\n1,2\n'.encode('utf-16')
    archive(path,[('folder/',b''),('folder/data.csv',raw)])
    frame=m._read_csv_input(path,compression='zip',encoding='utf-16',max_bytes=len(raw),expected_sha256=hashlib.sha256(raw).hexdigest(),expected_columns=['a','b'])
    assert frame.iloc[0].tolist()==[1,2]
    with pytest.raises(ValueError,match='byte limit'):m._read_csv_input(path,compression='zip',max_bytes=len(raw)-1)

@pytest.mark.parametrize('members',[[],[('a.csv',b'a\n1\n'),('b.csv',b'b\n2\n')]])
def test_ambiguous_zip_rejected_before_pandas(tmp_path,members,monkeypatch):
    path=tmp_path/'supplier.bin';archive(path,members)
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no ambiguous archive parsing'))
    with pytest.raises(ValueError,match='exactly one'):m._read_csv_input(path,compression='zip')

def test_corrupt_zip_and_stream_decompression_use_controlled_errors(tmp_path):
    path=tmp_path/'bad.bin';path.write_bytes(b'not zip')
    with pytest.raises(ValueError,match='ZIP'):m._read_csv_input(path,compression='zip')
    source=BytesIO(b'not zip')
    with pytest.raises(ValueError,match='local file'):m._read_csv_input(source,compression='zip')
    assert source.tell()==0 and not source.closed

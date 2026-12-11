from io import StringIO,BytesIO
import gzip
import pytest
import forecast as m

@pytest.mark.parametrize('header,match',[('a,a','unique'),('a, ','empty')])
@pytest.mark.parametrize('binary',[False,True])
def test_invalid_header_precedes_body_scan_and_restores_stream(header,match,binary,monkeypatch):
    raw=header+'\n1,2,3\n'
    stream=BytesIO(raw.encode()) if binary else StringIO(raw)
    monkeypatch.setattr(m,'_validate_record_width',lambda *a,**kw:pytest.fail('reject the header before scanning body'))
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('reject before pandas'))
    with pytest.raises(ValueError,match=match):m._read_csv_input(stream)
    assert stream.tell()==0 and not stream.closed

def test_invalid_compressed_header_fails_before_body_scan(tmp_path,monkeypatch):
    path=tmp_path/'bad.csv.gz';path.write_bytes(gzip.compress(b'a,a\n1,2,3\n'))
    monkeypatch.setattr(m,'_validate_record_width',lambda *a,**kw:pytest.fail('must not scan invalid-schema body'))
    with pytest.raises(ValueError,match='unique'):m._read_csv_input(path)

def test_valid_header_still_checks_all_body_records():
    with pytest.raises(ValueError,match='same number'):m._read_csv_input(StringIO('a,b\n1,2,3\n'))

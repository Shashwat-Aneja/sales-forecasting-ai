from io import StringIO, BytesIO
import gzip
import pytest
from forecast import _read_csv_input

@pytest.mark.parametrize('binary',[False,True])
def test_embedded_nul_headers_rejected_before_pandas(binary,monkeypatch):
    import forecast
    monkeypatch.setattr(forecast.pd,'read_csv',lambda *a,**k:pytest.fail('ambiguous header must not reach pandas'))
    raw='date,amount\x00first,amount\x00second,type\n2026-11-29,10,999,revenue\n'
    source=BytesIO(raw.encode()) if binary else StringIO(raw)
    with pytest.raises(ValueError,match='NUL'):_read_csv_input(source)
    assert source.tell()==0 and not source.closed

def test_compressed_nul_header_is_rejected(tmp_path):
    path=tmp_path/'a.csv.gz';path.write_bytes(gzip.compress(b'a\x00x,a\x00y\n1,2\n'))
    with pytest.raises(ValueError,match='NUL'):_read_csv_input(path)

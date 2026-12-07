from io import StringIO,BytesIO
import hashlib
import pytest
import forecast as m

def test_nfc_headers_compose_with_utf16_digest_raw_schema_and_aliases():
    raw=' cafe\u0301 ,value\ncoffee,2\n'.encode('utf-16')
    frame=m._read_csv_input(BytesIO(raw),encoding='utf-16',expected_sha256=hashlib.sha256(raw).hexdigest(),expected_columns=[' cafe\u0301 ','value'],strip_headers=True,normalize_headers=True,column_map={'café':'label'})
    assert frame.columns.tolist()==['label','value'] and frame.iloc[0].tolist()==['coffee',2]
    assert m._read_csv_input(StringIO('cafe\u0301,value\ncoffee,2\n')).columns[0]=='cafe\u0301'

def test_canonical_collisions_fail_before_pandas_and_keep_stream_open(monkeypatch):
    source=StringIO('café,cafe\u0301\n1,2\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no ambiguous columns'))
    with pytest.raises(ValueError,match='duplicate'):m._read_csv_input(source,normalize_headers=True)
    assert source.tell()==0 and not source.closed

@pytest.mark.parametrize('value',[None,0,'false',[]])
def test_bad_normalization_mode_precedes_open(value):
    with pytest.raises(ValueError,match='normalize_headers'):m._read_csv_input('missing.csv',normalize_headers=value)

def test_normalization_requires_inspectable_source(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no network'))
    with pytest.raises(ValueError,match='local path'):m._read_csv_input('https://example.invalid/input.csv',normalize_headers=True)

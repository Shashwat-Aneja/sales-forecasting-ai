from io import StringIO
import gzip
import pytest
import forecast as m

def test_casefolding_composes_with_trimming_nfc_raw_schema_and_aliases():
    source=StringIO(' CAFE\u0301 ,VALUE\ncoffee,2\n')
    frame=m._read_csv_input(source,expected_columns=[' CAFE\u0301 ','VALUE'],strip_headers=True,casefold_headers=True,normalize_headers=True,column_map={'café':'label'})
    assert frame.columns.tolist()==['label','value'] and frame.iloc[0].tolist()==['coffee',2]
    assert m._read_csv_input(StringIO('VALUE\n2\n')).columns.tolist()==['VALUE']

def test_unicode_casefold_collisions_fail_before_pandas(monkeypatch):
    source=StringIO('Straße,STRASSE\n1,2\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no ambiguous headers'))
    with pytest.raises(ValueError,match='duplicate'):m._read_csv_input(source,casefold_headers=True)
    assert source.tell()==0 and not source.closed

@pytest.mark.parametrize('value',[None,0,'false',[]])
def test_invalid_mode_precedes_open(value):
    with pytest.raises(ValueError,match='casefold_headers'):m._read_csv_input('missing.csv',casefold_headers=value)

def test_cli_composes_compression_casefolding_and_record_budget(tmp_path,monkeypatch):
    path=tmp_path/'supplier.bin';path.write_bytes(gzip.compress('CAFE\u0301,B\ncoffee,2\n'.encode('utf-16')))
    original=m.pd.read_csv;seen=[]
    def read(*a,**kw):
        frame=original(*a,**kw);seen.append(frame.columns.tolist());return frame
    monkeypatch.setattr(m.pd,'read_csv',read)
    args=[str(path),'--input-compression','detect','--encoding','utf-16','--casefold-headers','--normalize-headers','--max-record-chars','8']
    try:m.main(args)
    except SystemExit:pass
    assert seen==[['café','b']]

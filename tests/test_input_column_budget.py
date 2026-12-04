from io import StringIO,BytesIO
import pytest
import forecast as m

@pytest.mark.parametrize('binary',[False,True])
def test_header_column_budget_precedes_body_scan_and_restores_stream(binary,monkeypatch):
    raw='a,b,c\n"unfinished';source=BytesIO(raw.encode()) if binary else StringIO(raw)
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('must reject before pandas'))
    with pytest.raises(ValueError,match='column limit'):m._read_csv_input(source,max_columns=2)
    assert source.tell()==0 and not source.closed

def test_column_admission_allows_boundary_and_composes_with_header_trimming():
    frame=m._read_csv_input(StringIO(' a , b \n1,2\n'),max_columns=2,strip_headers=True)
    assert frame.columns.tolist()==['a','b'] and frame.iloc[0].tolist()==[1,2]

@pytest.mark.parametrize('limit',[0,True,10001,'2'])
def test_invalid_budget_rejected_before_open(limit):
    with pytest.raises(ValueError,match='max_columns'):m._read_csv_input('missing.csv',max_columns=limit)

def test_url_admission_fails_before_pandas_network_io(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no network'))
    with pytest.raises(ValueError,match='local path'):m._read_csv_input('https://example.invalid/input.csv',max_columns=2)

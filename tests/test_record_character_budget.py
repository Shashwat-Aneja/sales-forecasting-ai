from io import StringIO,BytesIO
import pytest
import forecast as m

def test_oversized_record_stops_block_reading_before_pandas_and_rewinds(monkeypatch):
    class Spy(StringIO):
        chars=0
        def read(self,n=-1):
            chunk=super().read(n);self.chars+=len(chunk);return chunk
    source=Spy('a,b\n'+('x'*1000000)+',2\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('reject before pandas'))
    with pytest.raises(ValueError,match='record.*character limit'):m._read_csv_input(source,max_record_chars=16)
    assert source.chars<=65536 and source.tell()==0 and not source.closed

@pytest.mark.parametrize('newline',['\n','\r','\r\n'])
def test_exact_record_boundary_excludes_terminator_and_not_header(newline):
    raw='long_header,b'+newline+'1,2'+newline
    assert m._read_csv_input(StringIO(raw),max_record_chars=3).iloc[0].tolist()==[1,2]
    with pytest.raises(ValueError,match='record.*character limit'):m._read_csv_input(StringIO(raw),max_record_chars=2)

def test_quoted_internal_newlines_count_as_record_characters():
    raw='a,b\n"a\nb",2\n'
    assert m._read_csv_input(BytesIO(raw.encode()),max_record_chars=7).iloc[0,0]=='a\nb'
    with pytest.raises(ValueError,match='record.*character limit'):m._read_csv_input(StringIO(raw),max_record_chars=6)

@pytest.mark.parametrize('limit',[True,0,16777217,'3'])
def test_invalid_budget_precedes_open(limit):
    with pytest.raises(ValueError,match='max_record_chars'):m._read_csv_input('missing.csv',max_record_chars=limit)

def test_url_record_admission_is_rejected_before_network(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no network'))
    with pytest.raises(ValueError,match='local path'):m._read_csv_input('https://example.invalid/data.csv',max_record_chars=3)

from io import StringIO,BytesIO
import pytest
import forecast as m

@pytest.mark.parametrize('prefix',['','\n'*50])
def test_header_budget_stops_before_large_fields_or_prefix_and_rewinds(prefix,monkeypatch):
    class Spy(StringIO):
        chars=0
        def read(self,n=-1):
            chunk=super().read(n);self.chars+=len(chunk);return chunk
    source=Spy(prefix+'x'*200000+',b\n1,2\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no pandas'))
    with pytest.raises(ValueError,match='header.*character limit'):m._read_csv_input(source,max_header_chars=16)
    assert source.chars<=17 and source.tell()==0 and not source.closed

def test_header_budget_ends_before_body_and_counts_utf16_characters_not_bytes():
    source=BytesIO('a,b\n"very long body",2\n'.encode('utf-16'))
    frame=m._read_csv_input(source,encoding='utf-16',max_header_chars=4)
    assert frame.iloc[0,0]=='very long body'
    with pytest.raises(ValueError,match='character limit'):m._read_csv_input(BytesIO('a,b\n1,2\n'.encode()),max_header_chars=3)

def test_quoted_multiline_header_and_crlf_are_counted():
    raw='"a\nb",c\r\n1,2\r\n';header='"a\nb",c\r\n'
    assert m._read_csv_input(StringIO(raw),max_header_chars=len(header)).columns.tolist()==['a\nb','c']
    with pytest.raises(ValueError,match='character limit'):m._read_csv_input(StringIO(raw),max_header_chars=len(header)-1)

@pytest.mark.parametrize('limit',[True,0,16777217,'4'])
def test_invalid_budget_fails_before_open(limit):
    with pytest.raises(ValueError,match='max_header_chars'):m._read_csv_input('missing.csv',max_header_chars=limit)

def test_url_budget_rejects_before_network(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('no network'))
    with pytest.raises(ValueError,match='local path'):m._read_csv_input('https://example.invalid/input.csv',max_header_chars=4)

def test_cr_only_header_budget_does_not_charge_first_body_character():
    frame=m._read_csv_input(StringIO('a,b\r1,2\r'),max_header_chars=4)
    assert frame.iloc[0].tolist()==[1,2]
    frame=m._read_csv_input(StringIO('"a\rb",c\r1,2\r'),max_header_chars=8)
    assert frame.columns.tolist()==['a\rb','c']

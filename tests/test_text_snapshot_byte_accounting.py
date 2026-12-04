from io import StringIO
import pytest
from forecast import _snapshot_csv_input

def test_multibyte_over_budget_input_stops_before_reading_a_character_budget():
    class Spy(StringIO):
        characters=0
        def read(self,n=-1):
            chunk=super().read(n);self.characters+=len(chunk);return chunk
    source=Spy('🙂'*300000)
    with pytest.raises(ValueError,match='byte limit'):_snapshot_csv_input(source,262144,'utf-8')
    assert source.characters<=131072 and source.tell()==0 and not source.closed

@pytest.mark.parametrize('encoding',['utf-8','utf-8-sig','cp1252','latin-1'])
def test_incremental_encoding_preserves_digest_bytes_and_single_bom(encoding):
    text='label,value\n'+('é,2\n'*20000);raw=text.encode(encoding);source=StringIO(text)
    assert _snapshot_csv_input(source,len(raw),encoding).getvalue()==raw
    assert source.tell()==0 and not source.closed

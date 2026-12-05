from io import StringIO
import pytest
import forecast as m

def test_structural_scan_uses_bounded_block_reads_and_restores_position():
    class Spy(StringIO):
        calls=0
        sizes=[]
        def read(self,n=-1):
            self.calls+=1;self.sizes.append(n);return super().read(n)
    source=Spy('a,b\n'+('1,2\n'*40000))
    assert m._reject_duplicate_headers(source)==['a','b']
    assert source.calls < 10 and all(n in (0,65536) for n in source.sizes)
    assert source.tell()==0 and not source.closed

@pytest.mark.parametrize('newline',['\r','\n','\r\n'])
def test_chunk_boundary_crlf_and_quoted_newlines_preserve_records(newline):
    # First CR lands at the end of the first block; LF starts the next block.
    header='a,b'+(' '*65532)+newline
    source=StringIO(header+'"one'+newline+'two",3'+newline)
    assert len(m._reject_duplicate_headers(source))==2
    assert source.tell()==0 and not source.closed

def test_buffered_scan_still_rejects_malformed_tail_and_rewinds():
    source=StringIO('a,b\n'+('1,2\n'*20000)+'"unfinished')
    with pytest.raises(ValueError,match='corrupt|incomplete'):m._reject_duplicate_headers(source)
    assert source.tell()==0 and not source.closed

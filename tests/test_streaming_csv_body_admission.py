from io import StringIO
import pytest
import forecast as m

@pytest.mark.parametrize('newline',['\n','\r','\r\n'])
def test_large_physical_body_is_validated_in_bounded_blocks(newline,monkeypatch):
    body='"'+('x'*250000)+newline+'tail",2'+newline
    source=StringIO('a,b'+newline+body);seen=[];original=m._validate_record_width
    def validate(lines,*args,**kwargs):
        def blocks():
            for block in lines:
                seen.append(len(block));yield block
        return original(blocks(),*args,**kwargs)
    monkeypatch.setattr(m,'_validate_record_width',validate)
    assert m._reject_duplicate_headers(source)==['a','b']
    assert max(seen)<=65536 and sum(seen)==len(body)
    assert source.tell()==0 and not source.closed

@pytest.mark.parametrize('tail',['\x00,2\n','"unterminated','1,2,3\n'])
def test_chunked_body_keeps_syntax_nul_and_width_admission(tail):
    source=StringIO('a,b\n'+('1,2\n'*20000)+tail)
    with pytest.raises(ValueError):m._reject_duplicate_headers(source)
    assert source.tell()==0 and not source.closed

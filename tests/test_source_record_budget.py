from io import StringIO
import pytest
import forecast as m

def test_blank_body_records_count_toward_source_budget_before_pandas(monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('reject raw record excess first'))
    stream=StringIO('a,b\n\n\n1,2\n')
    with pytest.raises(ValueError,match='source record limit'):m._read_csv_input(stream,max_records=2)
    assert stream.tell()==0 and not stream.closed

@pytest.mark.parametrize('ending',['\n','\r','\r\n',''])
def test_record_budget_counts_terminators_once_and_unterminated_tail(ending):
    assert len(m._read_csv_input(StringIO('a,b\n1,2'+ending),max_records=1))==1
    with pytest.raises(ValueError,match='source record limit'):m._read_csv_input(StringIO('a,b\n1,2'+(ending or '\n')+'3,4'),max_records=1)

def test_quoted_or_escaped_newlines_do_not_spend_extra_records():
    assert m._read_csv_input(StringIO('a,b\n"x\ny",z\n'),max_records=1).a.tolist()==['x\ny']
    assert m._read_csv_input(StringIO('a,b\nx'+chr(92)+'\ny,z\n'),escapechar=chr(92),max_records=1).a.tolist()==['x\ny']

@pytest.mark.parametrize('limit',[True,0,-1,1.5,'1',10000001])
def test_invalid_source_budget_precedes_open(limit):
    with pytest.raises(ValueError,match='max_records'):m._read_csv_input('missing.csv',max_records=limit)

def test_cli_forwards_raw_record_budget_before_actual_parser(tmp_path,monkeypatch):
    path=tmp_path/'input.csv';path.write_text('a,b\n\n\n1,2\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('raw records exceed limit'))
    assert m.main([str(path),'--max-source-records','1'])==1

from io import StringIO
import pytest
import forecast as m

@pytest.mark.parametrize('ending',['\n','\r','\r\n'])
def test_supported_record_terminators_are_accepted(ending):
    assert len(m._read_csv_input(StringIO('a,b\n1,2'+ending),require_record_terminator=True))==1

@pytest.mark.parametrize('tail',['1,2','  ','"x\ny",z','x'+chr(92)+'\ny,z'])
def test_unterminated_raw_record_is_rejected_before_pandas_and_rewinds(tail,monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('require terminated record first'))
    stream=StringIO('a,b\n'+tail)
    with pytest.raises(ValueError,match='record terminator'):m._read_csv_input(stream,escapechar=chr(92),require_record_terminator=True)
    assert stream.tell()==0 and not stream.closed

def test_default_preserves_existing_unterminated_csv_support():
    assert m._read_csv_input(StringIO('a,b\n1,2')).iloc[0].tolist()==[1,2]

@pytest.mark.parametrize('value',[None,0,1,'yes',[]])
def test_termination_policy_type_precedes_open(value):
    with pytest.raises(ValueError,match='require_record_terminator'):m._read_csv_input('missing.csv',require_record_terminator=value)

def test_cli_enforces_record_termination_before_pandas(tmp_path,monkeypatch):
    path=tmp_path/'input.csv';path.write_text('a,b\n1,2')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('unterminated record must fail first'))
    assert m.main([str(path),'--require-record-terminator'])==1

from io import StringIO,BytesIO
import pytest
import forecast as m

@pytest.mark.parametrize('raw,limit',[('a,b\nabc,def\n',3),('a,b\n"a,b",z\n',5),('a,b\n"a\nb",z\n',5),('a,b\n"a""b",z\n',6),('a,b\nüé,z\r\n',2)])
def test_field_budget_accepts_exact_raw_character_boundary(raw,limit):
    frame=m._read_csv_input(StringIO(raw),max_field_chars=limit,keep_na_text=True)
    assert len(frame)==1 and frame.shape[1]==2
    with pytest.raises(ValueError,match='field exceeds'):m._read_csv_input(StringIO(raw),max_field_chars=limit-1)

def test_unselected_field_is_bounded_before_pandas_and_stream_restores(monkeypatch):
    stream=BytesIO(b'a,b\n1,oversized\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('admit entire source first'))
    with pytest.raises(ValueError,match='field exceeds'):m._read_csv_input(stream,input_columns=['a'],max_field_chars=4)
    assert stream.tell()==0 and not stream.closed

def test_field_counter_survives_streaming_block_boundary():
    raw='a,b\n'+('x'*65540)+',y\n'
    assert len(m._read_csv_input(StringIO(raw),max_field_chars=65540))==1
    with pytest.raises(ValueError,match='field exceeds'):m._read_csv_input(StringIO(raw),max_field_chars=65539)

@pytest.mark.parametrize('limit',[True,0,-1,1.5,'4',16777217])
def test_field_policy_precedes_open(limit,monkeypatch):
    monkeypatch.setattr(m,'_local_csv_source',lambda *a,**kw:pytest.fail('policy must precede file access'))
    with pytest.raises(ValueError,match='max_field_chars'):m._read_csv_input('missing.csv',max_field_chars=limit)

def test_field_budget_is_independent_of_total_record_size_and_header():
    assert m._read_csv_input(StringIO('long_header,b\nab,cd\nab,cd'),max_field_chars=2).shape==(2,2)

def test_cli_applies_field_budget_before_actual_pandas(tmp_path,monkeypatch):
    path=tmp_path/'input.csv';path.write_text('a,b\n1,oversized\n')
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('field must be admitted first'))
    assert m.main([str(path),'--max-field-chars','3'])==1

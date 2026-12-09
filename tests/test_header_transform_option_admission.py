from io import StringIO
import pytest
import forecast as m

@pytest.mark.parametrize('mode',['strip_headers','normalize_headers','casefold_headers'])
@pytest.mark.parametrize('options',[{'header':None},{'names':['x']},{'header':0,'names':['x']}])
def test_header_transform_conflicts_fail_before_open(mode,options,monkeypatch):
    monkeypatch.setattr(m,'_local_csv_source',lambda *a,**kw:pytest.fail('must reject before file access'))
    with pytest.raises(ValueError,match='header and names'):m._read_csv_input('missing.csv',**{mode:True},**options)

def test_explicit_reader_names_remain_available_without_header_transforms():
    frame=m._read_csv_input(StringIO('a,b\n1,2\n'),header=0,names=['x','y'])
    assert frame.columns.tolist()==['x','y'] and frame.iloc[0].tolist()==[1,2]

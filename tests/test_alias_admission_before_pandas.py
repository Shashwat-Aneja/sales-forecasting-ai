from io import StringIO
import pytest
import forecast as m

@pytest.mark.parametrize('mapping,projection,match',[({'a':'b'},None,'duplicate'),({'missing':'x'},None,'not found'),({'b':'x'},['a'],'not found')])
def test_invalid_alias_layout_precedes_pandas_or_converter_work(mapping,projection,match,monkeypatch):
    monkeypatch.setattr(m.pd,'read_csv',lambda *a,**kw:pytest.fail('admit aliases before pandas/converters'))
    stream=StringIO('a,b\n1,2\n')
    with pytest.raises(ValueError,match=match):m._read_csv_input(stream,column_map=mapping,input_columns=projection)
    assert stream.tell()==0 and not stream.closed

def test_alias_admission_uses_transformed_projected_source_names():
    frame=m._read_csv_input(StringIO(' A , B ,extra\n1,2,3\n'),strip_headers=True,casefold_headers=True,input_columns=['b','a'],column_map={'a':'x','b':'y'})
    assert frame.columns.tolist()==['x','y'] and frame.iloc[0].tolist()==[1,2]

def test_explicit_pandas_names_keep_existing_alias_semantics():
    frame=m._read_csv_input(StringIO('a,b\n1,2\n'),header=0,names=['x','y'],column_map={'x':'z'})
    assert frame.columns.tolist()==['z','y']

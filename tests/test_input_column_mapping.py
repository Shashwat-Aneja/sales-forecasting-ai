from io import StringIO
import pytest
from forecast import _read_csv_input

def test_mapping_preserves_identifier_converter_semantics():
    frame=_read_csv_input(StringIO('supplier_id,value\n001,1\nNA,2\n'),column_map={'supplier_id':'id'}, converters={"id":lambda value:"__id__"+value})
    assert frame.columns.tolist()==['id','value'] and frame.id.tolist()==["__id__001","__id__NA"]

@pytest.mark.parametrize('mapping',[{'missing':'x'},{'a':'b'},{'a':'x','b':'x'}])
def test_missing_and_colliding_mappings_fail(mapping):
    with pytest.raises(ValueError):_read_csv_input(StringIO('a,b\n1,2\n'),column_map=mapping)

def test_simultaneous_mapping_cycles_are_supported():
    frame=_read_csv_input(StringIO('a,b\n1,2\n'),column_map={'a':'b','b':'a'})
    assert frame.columns.tolist()==['b','a'] and frame.iloc[0].tolist()==[1,2]

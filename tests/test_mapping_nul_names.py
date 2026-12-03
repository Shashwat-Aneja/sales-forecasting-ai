from io import StringIO
import pytest
from forecast import _read_csv_input

@pytest.mark.parametrize('mapping',[{'a':'a\x00hidden'},{'a\x00hidden':'a'}])
def test_mapping_cannot_introduce_or_reference_nul_header_names(mapping):
    with pytest.raises(ValueError,match='NUL'):_read_csv_input(StringIO('a,b\n1,2\n'),column_map=mapping)

def test_literal_unicode_and_quoted_punctuation_targets_remain_supported():
    assert _read_csv_input(StringIO('a,b\n1,2\n'),column_map={'a':'é, label'}).columns.tolist()==['é, label','b']

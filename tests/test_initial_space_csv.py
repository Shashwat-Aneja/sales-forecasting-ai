from io import StringIO
import pytest
from forecast import _read_csv_input

def test_opt_in_spaces_apply_to_headers_and_fields():
    raw='a, label\n1, "  kept"\n'
    frame=_read_csv_input(StringIO(raw),skip_initial_space=True)
    assert frame.columns.tolist()==['a','label'] and frame.label.tolist()==['  kept']
    assert _read_csv_input(StringIO(raw)).columns.tolist()==['a',' label']

def test_space_normalized_duplicate_headers_are_rejected():
    with pytest.raises(ValueError,match='duplicate'):
        _read_csv_input(StringIO('a, a\n1,2\n'),skip_initial_space=True)

def test_non_boolean_option_fails_before_io():
    with pytest.raises(ValueError,match='boolean'):_read_csv_input('missing',skip_initial_space=1)

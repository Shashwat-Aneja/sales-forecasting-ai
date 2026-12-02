from io import StringIO
import pytest
import forecast as m

def test_decimal_comma_with_supplier_mapping_and_literal_ids():
    frame=m._read_csv_input(StringIO('supplier_id;amount\n001;1,25\nNA;2,5\n'),delimiter=';',decimal=',',column_map={'supplier_id':'id'},converters={"id":lambda value:"__id__"+value})
    assert frame.amount.tolist()==[1.25,2.5] and frame.id.tolist()==["__id__001","__id__NA"]

@pytest.mark.parametrize('decimal',[None,'','xx',';'])
def test_invalid_decimal_is_rejected_before_open(decimal):
    with pytest.raises(ValueError,match='decimal'):m._read_csv_input('missing.csv',decimal=decimal)

def test_cli_exposes_decimal_dialect_option(capsys):
    with pytest.raises(SystemExit) as exc:m.main(['--help'])
    assert exc.value.code==0 and '--decimal' in capsys.readouterr().out

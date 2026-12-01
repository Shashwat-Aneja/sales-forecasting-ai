from io import StringIO
import pytest
import forecast as m

def test_single_quote_dialect_is_shared_by_validation_mapping_and_parser():
    frame=m._read_csv_input(StringIO("'source,label',value\n'Bob''s, shop',2\n"),quotechar="'",column_map={'source,label':'label'})
    assert frame.columns.tolist()==['label','value']
    assert frame.iloc[0].tolist()==["Bob's, shop",2]

def test_single_quote_duplicate_header_is_rejected():
    with pytest.raises(ValueError,match='unique'):m._read_csv_input(StringIO("'a,b','a,b'\n1,2\n"),quotechar="'")

@pytest.mark.parametrize('quote',[None,'','xx','|'])
def test_invalid_quote_fails_before_opening_source(quote):
    with pytest.raises(ValueError,match='quotechar'):m._read_csv_input('does-not-exist.csv',quotechar=quote)

def test_cli_exposes_quote_option(capsys):
    with pytest.raises(SystemExit) as exit:m.main(['--help'])
    assert exit.value.code==0 and '--quotechar' in capsys.readouterr().out

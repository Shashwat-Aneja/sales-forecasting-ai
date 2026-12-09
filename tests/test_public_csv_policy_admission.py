import pytest
import forecast as m

@pytest.mark.parametrize("name",["keep_na_text","strip_headers","skip_initial_space"])
@pytest.mark.parametrize("value",[None,0,[],"false"])
def test_public_policy_validation_precedes_file_open(name,value,monkeypatch,capsys):
    monkeypatch.setattr(m,"_local_csv_source",lambda *a,**kw:pytest.fail("must reject before opening input"))
    m.forecast_sales("missing.csv",**{name:value})
    output=capsys.readouterr()
    assert name in output.out+output.err

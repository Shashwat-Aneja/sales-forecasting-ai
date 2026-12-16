import io

import pytest
import forecast as m


@pytest.mark.parametrize("blank", ["\n", "\r", "\r\n", " \t\n", "  "])
def test_reject_blank_records_before_materialization(monkeypatch, blank):
    source = io.StringIO('a,b\r\n"x\ny",2\r\n' + blank)
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("blank row dropped"))
    with pytest.raises(ValueError, match="Blank CSV source record 2"):
        m._read_csv_input(source, reject_blank_records=True)
    assert source.tell() == 0


def test_quoted_empty_delimiters_and_multiline_fields_remain_data():
    raw = '\na,b\n,\n"",2\n"x\n\ny",3\n'
    assert len(m._read_csv_input(io.StringIO(raw), reject_blank_records=True)) == 3
    assert len(m._read_csv_input(io.StringIO("a,b\n\n1,2\n"))) == 1


@pytest.mark.parametrize("value", [1, 0, "yes", None])
def test_type_check_precedes_open(value):
    with pytest.raises(ValueError, match="reject_blank_records"):
        m._read_csv_input("missing.csv", reject_blank_records=value)


def test_cli_enforces_blank_record_policy(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("blank row dropped"))
    assert m.main([str(path), "--reject-blank-records"]) == 1

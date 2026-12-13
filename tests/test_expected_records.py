from io import StringIO

import pytest
import forecast as m


@pytest.mark.parametrize("count, reason", [(1, "exceeds"), (3, "falls short")])
def test_manifest_mismatch_precedes_pandas(count, reason, monkeypatch):
    stream = StringIO("a,b\n1,2\n3,4\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("mismatch"))
    with pytest.raises(ValueError, match=reason):
        m._read_csv_input(stream, expected_records=count)
    assert stream.tell() == 0


def test_count_includes_body_blanks_and_unterminated_tail_but_not_quoted_breaks():
    data = '\na,b\r\n\r\n"x\ny",2\r\n3,4'
    assert len(m._read_csv_input(StringIO(data), expected_records=3)) == 2
    assert m._read_csv_input(StringIO("a,b\n"), expected_records=0).empty


@pytest.mark.parametrize("value", [False, -1, 1.5, "4"])
def test_invalid_contract_before_open(value):
    with pytest.raises(ValueError, match="expected_records"):
        m._read_csv_input("missing.csv", expected_records=value)


def test_cli_rejects_contract_violation(tmp_path, monkeypatch):
    path = tmp_path / "input.csv"
    path.write_text("a,b\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("contract ignored"))
    assert m.main([str(path), "--expected-records", "2"]) == 1

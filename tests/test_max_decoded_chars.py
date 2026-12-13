from io import StringIO

import pytest
import forecast as m


def test_decoded_limit_counts_characters_and_restores_stream():
    data = "\na,b\r\né,2\r\n"
    stream = StringIO(data)
    with pytest.raises(ValueError, match="decoded character limit"):
        m._read_csv_input(stream, max_decoded_chars=len(data) - 1)
    assert stream.tell() == 0
    assert m._read_csv_input(stream, max_decoded_chars=len(data)).iloc[0, 0] == "é"


def test_gzip_expansion_is_bounded_across_read_blocks(tmp_path, monkeypatch):
    import gzip
    path = tmp_path / "large.csv.gz"
    path.write_bytes(gzip.compress(b"a,b\n" + b"x" * 90000 + b",2\n"))
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("over budget"))
    with pytest.raises(ValueError, match="decoded character limit"):
        m._read_csv_input(path, max_decoded_chars=70000)


@pytest.mark.parametrize("value", [False, -1, 1.5, "4"])
def test_invalid_contract_before_open(value):
    with pytest.raises(ValueError, match="max_decoded_chars"):
        m._read_csv_input("missing.csv", max_decoded_chars=value)


def test_cli_rejects_contract_violation(tmp_path, monkeypatch):
    path = tmp_path / "input.csv"
    path.write_text("a,b\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("contract ignored"))
    assert m.main([str(path), "--max-decoded-chars", "2"]) == 1

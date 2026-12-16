import io

import pytest
import forecast as m


def test_multibyte_trail_byte_is_not_an_escape(tmp_path):
    import gzip
    import hashlib
    raw = "名前,値\n表,2\n".encode("cp932")
    assert b"\x95\x5c" in raw
    path = tmp_path / "report.gz"
    path.write_bytes(gzip.compress(raw))
    result = m._read_csv_input(path, encoding="cp932", escapechar=chr(92),
                      expected_sha256=hashlib.sha256(raw).hexdigest(),
                      expected_columns=["名前", "値"], max_bytes=len(raw))
    assert result.iloc[0].tolist() == ["表", 2]
    with pytest.raises(ValueError, match="byte limit"):
        m._read_csv_input(path, encoding="cp932", max_bytes=len(raw) - 1)


def test_incomplete_multibyte_input_restores_stream():
    source = io.BytesIO(b"a,b\n1,\x95")
    with pytest.raises(UnicodeDecodeError):
        m._read_csv_input(source, encoding="cp932")
    assert source.tell() == 0 and not source.closed


def test_cli_accepts_cp932_and_reaches_schema_check(tmp_path, monkeypatch, capsys):
    path = tmp_path / "data.csv"
    path.write_bytes("名前,値\n表,2\n".encode("cp932"))
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("schema mismatch"))
    assert m.main([str(path), "--encoding", "cp932", "--require-column", "other"]) == 1
    out = capsys.readouterr()
    assert "missing required" in out.out + out.err

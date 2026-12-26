
import pytest
import forecast as m


@pytest.mark.parametrize("tail,reason", [
    ('"secret', "quoted record"),
    ('"secret"x', "closing quote"),
    ('secret' + chr(92), "escaped record"),
])
def test_diagnostics_exclude_data(tmp_path, tail, reason):
    path = tmp_path / "batch.csv"
    path.write_bytes(('a,b\r\n1,"x\ny"\r\n\r\n2,' + tail).encode())
    with pytest.raises(ValueError, match="source record 3, field 2") as caught:
        m._read_csv_input(path, escapechar=chr(92))
    assert reason in str(caught.value)
    assert "secret" not in str(caught.value)

import io

import pytest
import forecast as m


@pytest.mark.parametrize("char", ["\x1b", "\x7f", "\x85", "\x0b"])
def test_control_policy(char):
    stream = io.StringIO('a,b\n1,"foo'+char+'bar"\n')
    with pytest.raises(ValueError, match="control character"):
        m._read_csv_input(stream, reject_controls=True)
    assert stream.tell() == 0


def test_tab_and_newline(tmp_path):
    path = tmp_path / "export.csv"
    path.write_bytes(b'a,b\r\n1,"x\ty\nz"\r\n')
    assert m._read_csv_input(path, reject_controls=True).iloc[0, 1] == "x\ty\nz"
    path.write_bytes(b"a,b\x1b\n1,2\n")
    assert m.main([str(path), "--reject-controls"]) == 1


def test_invalid_policy():
    with pytest.raises(ValueError, match="reject_controls"):
        m._read_csv_input("missing.csv", reject_controls=1)

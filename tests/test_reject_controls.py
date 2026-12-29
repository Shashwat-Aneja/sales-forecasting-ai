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


@pytest.mark.parametrize("bounded", [False, True])
def test_reject_controls_after_buffer_boundary(bounded):
    # The prohibited character lies beyond the first 64 KiB parser read.
    raw = b"ignored prefix" + b"a,b\n1," + b"x" * 70000 + b"\x1b\n"
    stream = io.BytesIO(raw)
    start = len(b"ignored prefix")
    stream.seek(start)
    options = {"max_bytes": len(raw)} if bounded else {}
    with pytest.raises(ValueError, match="control character"):
        m._read_csv_input(stream, reject_controls=True, **options)
    assert stream.tell() == start
    assert not stream.closed


def test_control_policy_compressed_input(tmp_path):
    import gzip

    path = tmp_path / "feed.csv.gz"
    with gzip.open(path, "wb") as out:
        out.write(b'a,b\n1,"x\ty"\n2,"late\x7f"\n')
    with pytest.raises(ValueError, match="control character"):
        m._read_csv_input(path, reject_controls=True)
    # The policy is opt-in; default ingestion preserves the text.
    assert m._read_csv_input(path).iloc[1, 1] == "late\x7f"

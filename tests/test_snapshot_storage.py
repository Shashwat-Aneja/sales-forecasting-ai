import io

import pytest
import forecast as m


@pytest.mark.parametrize("binary", [True, False])
def test_multiblock_snapshot_is_independent_and_rewindable(binary):
    data = "a,b\n" + ("é,2\n" * 50000)
    raw = data.encode("utf-8")
    source = io.BytesIO(b"xx" + raw) if binary else io.StringIO("xx" + data)
    source.seek(2)
    snapshot = m._snapshot_csv_input(source, len(raw), "utf-8")
    assert snapshot.tell() == 0
    assert source.tell() == 2
    source.close()
    assert snapshot.getbuffer() == raw
    assert snapshot.read() == raw
    snapshot.seek(0)
    assert snapshot.readline() == b"a,b\n"


def test_compressed_path_snapshot_survives_source_close(tmp_path):
    import gzip
    raw = b"a,b\n" + b"1,2\n" * 40000
    path = tmp_path / "data.csv.gz"
    path.write_bytes(gzip.compress(raw))
    snapshot = m._snapshot_csv_input(path, len(raw), "utf-8")
    assert snapshot.read() == raw
    with pytest.raises(ValueError, match="byte limit"):
        m._snapshot_csv_input(path, len(raw) - 1, "utf-8")

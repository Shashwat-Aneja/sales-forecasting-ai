import io

import pytest
import forecast as m


@pytest.mark.parametrize("label", ["BZhCode", "BZh", "BZh9sales", "BZh0"])
def test_plain_supplier_header(tmp_path, label):
    path = tmp_path / "feed.bz2"
    path.write_text(label + ",amount\n1,2\n")
    frame = m._read_csv_input(path, compression="detect")
    assert frame.columns.tolist() == [label, "amount"]


@pytest.mark.parametrize("level", range(1, 10))
def test_real_bzip2_with_no_extension(tmp_path, level):
    import bz2
    path = tmp_path / "feed"
    path.write_bytes(bz2.compress(b"a,b\n1,2\n", compresslevel=level))
    assert m._read_csv_input(path, compression="detect").iloc[0].tolist() == [1, 2]


def test_empty_compressed_stream_uses_end_marker(tmp_path):
    import bz2
    path = tmp_path / "feed"
    path.write_bytes(bz2.compress(b""))
    with m._local_csv_source(path, compression="detect") as stream:
        assert stream.read() == b""

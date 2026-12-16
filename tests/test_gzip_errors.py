import io

import pytest
import forecast as m


@pytest.mark.parametrize("options", [{}, {"encoding": "detect"}, {"max_bytes": 100}])
@pytest.mark.parametrize("damage", ["header", "crc"])
def test_corruption_does_not_echo_payload(tmp_path, options, damage):
    import gzip
    path = tmp_path / "input.gz"
    data = bytearray(gzip.compress(b"a,b\n1,2\n"))
    data[-8] ^= 1
    path.write_bytes(b"wrong" if damage == "header" else data)
    with pytest.raises(ValueError, match="corrupt or incomplete") as error:
        m._read_csv_input(path, **options)
    assert "b'wr'" not in str(error.value)


def test_snapshot_restores_caller_after_bad_gzip():
    import gzip
    with gzip.GzipFile(fileobj=io.BytesIO(b"wrong")) as stream:
        with pytest.raises(ValueError, match="corrupt or incomplete"):
            m._read_csv_input(stream, max_bytes=100)
        assert stream.tell() == 0 and not stream.closed


def test_missing_file_remains_a_filesystem_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        m._read_csv_input(tmp_path / "missing.gz")

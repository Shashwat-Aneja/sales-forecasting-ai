import zipfile

import pytest
import forecast as m


@pytest.mark.parametrize("options", [{}, {"max_bytes": 100}, {"encoding": "detect"}])
def test_bad_stream(tmp_path, options):
    path = tmp_path / "feed.bz2"
    path.write_bytes(b"bad feed")
    with pytest.raises(ValueError, match="corrupt") as caught:
        m._read_csv_input(path, **options)
    assert isinstance(caught.value.__cause__, OSError)


def test_disk_errors_preserved(tmp_path):
    path = tmp_path / "feed.bz2"
    path.touch()
    with pytest.raises(OSError, match="disk"):
        with m._local_csv_source(path):
            raise OSError(5, "disk")

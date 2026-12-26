import gzip
import os
import zipfile

import pytest
import forecast as m


@pytest.mark.parametrize("suffix", [".csv", ".GZ", ".zip"])
def test_file_system_bytes(tmp_path, suffix):
    path = tmp_path / ("café" + suffix)
    data = b"a,b\n1,2\n"
    if suffix == ".zip":
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("batch.csv", data)
    else:
        path.write_bytes(gzip.compress(data) if suffix == ".GZ" else data)

    class BytePath:
        def __fspath__(self):
            return os.fsencode(path)

    assert m._read_csv_input(BytePath()).iloc[0].tolist() == [1, 2]

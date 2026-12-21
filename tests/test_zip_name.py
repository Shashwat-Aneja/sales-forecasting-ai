import zipfile

import pytest
import forecast as m


@pytest.mark.parametrize("name", ["feedX.csv", "dir/X.csv"])
def test_ambiguous_name(tmp_path, name):
    path = tmp_path / "input.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(name, "a,b\n1,2\n")
        if "/" in name:
            archive.writestr("ok.csv", "a,b\n3,4\n")
    path.write_bytes(path.read_bytes().replace(name.encode(), name.replace("X", "\0").encode()))
    with pytest.raises(ValueError, match="NUL"):
        m._read_csv_input(path)

import io
import zipfile

import pytest
import forecast as m


@pytest.mark.parametrize("attributes", [0x10, 0x08, 0x12, 0x28])
def test_non_file_dos_attributes_fail_before_open(tmp_path, monkeypatch, attributes):
    path = tmp_path / "supplier.zip"
    info = zipfile.ZipInfo("data.csv")
    info.create_system = 0
    info.external_attr = attributes
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(info, "a,b\n1,2\n")
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda *a, **kw: pytest.fail("non-file opened"))
    with pytest.raises(ValueError, match="regular file"):
        m._read_csv_input(path)


def test_readonly_archive_bit_is_valid(tmp_path):
    path = tmp_path / "data.zip"
    info = zipfile.ZipInfo("data.csv")
    info.create_system = 0
    info.external_attr = 0x21
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(info, "a,b\n1,2\n")
    assert m._read_csv_input(path).iloc[0].tolist() == [1, 2]

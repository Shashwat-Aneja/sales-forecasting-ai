import zipfile

import pytest
import forecast as m


def test_member_selection_uses_one_pass(tmp_path, monkeypatch):
    path = tmp_path / "feed.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for i in range(100):
            archive.writestr(f"{i}.csv", f"a,b\n{i},2\n")
    original = zipfile.ZipFile.infolist
    calls = []

    def once(archive):
        calls.append(1)
        return original(archive)

    monkeypatch.setattr(zipfile.ZipFile, "infolist", once)
    assert m._read_csv_input(path, zip_member="99.csv").iloc[0, 0] == 99
    assert len(calls) == 1


def test_reject_empty_member_after_match(tmp_path, monkeypatch):
    path = tmp_path / "feed.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("ok.csv", "a,b\n1,2\n")
    original = zipfile.ZipFile.infolist
    monkeypatch.setattr(zipfile.ZipFile, "infolist", lambda z: original(z) + [zipfile.ZipInfo("")])
    with pytest.raises(ValueError, match="nonempty"):
        m._read_csv_input(path, zip_member="ok.csv")

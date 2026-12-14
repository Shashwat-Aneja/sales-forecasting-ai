import io
import zipfile

import pytest
import forecast as m


def test_select_one_nested_entry_with_integrity_and_size_checks(tmp_path):
    import hashlib
    path = tmp_path / "feed.bin"
    raw = b"a,b\n1,2\n"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("data.csv", "bad,bad\n")
        archive.writestr("reports/data.csv", raw)
    with pytest.raises(ValueError, match="exactly one"):
        m._read_csv_input(path, compression="detect")
    opts = dict(zip_member="reports/data.csv", compression="detect")
    result = m._read_csv_input(path, expected_sha256=hashlib.sha256(raw).hexdigest(), **opts)
    assert result.iloc[0].tolist() == [1, 2]
    with pytest.raises(ValueError, match="byte limit"):
        m._read_csv_input(path, max_bytes=4, **opts)


def test_absent_ambiguous_and_non_file_entries(tmp_path):
    path = tmp_path / "data.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("a.csv", "a,b\n1,2\n")
        with pytest.warns(UserWarning):
            archive.writestr("a.csv", "a,b\n2,3\n")
        archive.writestr("sub/", "")
        special = zipfile.ZipInfo("volume")
        special.external_attr = 8
        archive.writestr(special, "a,b\n")
    for name in ["A.csv", "a.csv", "sub/", "volume"]:
        with pytest.raises(ValueError, match="exactly one|regular file"):
            m._read_csv_input(path, zip_member=name)


@pytest.mark.parametrize("name", ["", "bad\x00name", 1, False])
def test_invalid_member_before_open(name):
    with pytest.raises(ValueError, match="zip_member"):
        m._read_csv_input("missing.zip", zip_member=name)


def test_selector_cannot_be_silently_ignored(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n1,2\n")
    for source in [path, io.StringIO("a,b\n"), "https://example.invalid/data.zip"]:
        with pytest.raises(ValueError, match="zip_member"):
            m._read_csv_input(source, zip_member="data.csv")


def test_cli_rejects_missing_entry_before_pandas(tmp_path, monkeypatch):
    path = tmp_path / "data.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("a.csv", "a,b\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("wrong file"))
    assert m.main([str(path), "--zip-member", "missing.csv"]) == 1

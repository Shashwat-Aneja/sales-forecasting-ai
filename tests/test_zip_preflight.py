import zipfile

import pytest
import forecast as m


@pytest.mark.parametrize("options", [{}, {"compression": "detect"}, {"encoding": "detect"}])
def test_large_selected_member_rejected_without_open(tmp_path, monkeypatch, options):
    path = tmp_path / "data.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("small.csv", "a,b\n1,2\n")
        archive.writestr("large.csv", "a,b\n" + "x" * 100000 + ",2\n")
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda *a, **kw: pytest.fail("opened large entry"))
    with pytest.raises(ValueError, match="byte limit"):
        m._read_csv_input(path, zip_member="large.csv", max_bytes=100, **options)


def test_only_selected_member_counts_at_exact_boundary(tmp_path):
    path = tmp_path / "data.zip"
    raw = "a,b\né,2\n".encode()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("large.csv", b"x" * 100000)
        archive.writestr("small.csv", raw)
    result = m._read_csv_input(path, zip_member="small.csv", max_bytes=len(raw))
    assert result.iloc[0, 0] == "é"

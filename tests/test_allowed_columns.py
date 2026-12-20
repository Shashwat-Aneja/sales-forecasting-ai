import io

import pytest
import forecast as m


def test_subset_reordering_and_required_fields():
    names = ["id", "amount", "memo"]
    frame = m._read_csv_input(io.StringIO("amount,id\n1,2\n"), allowed_columns=names, required_columns=["id"])
    assert frame.columns.tolist() == ["amount", "id"]
    assert names == ["id", "amount", "memo"]
    with pytest.raises(ValueError, match="missing required"):
        m._read_csv_input(io.StringIO("id\n1\n"), allowed_columns=names, required_columns=["memo"])


def test_projection_cannot_hide_unexpected_field(monkeypatch):
    source = io.BytesIO(b'id,private\n"unfinished')
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("unexpected field"))
    with pytest.raises(ValueError, match="outside the allowed") as err:
        m._read_csv_input(source, allowed_columns=["id"], input_columns=["id"])
    assert source.tell() == 0 and "private" not in str(err.value)


@pytest.mark.parametrize("value", [[], [" "], ["a", "a"], [2], "a"])
def test_invalid_allowlist_before_open(value):
    with pytest.raises(ValueError, match="allowed_columns"):
        m._read_csv_input("missing.csv", allowed_columns=value)


def test_cli_enforces_allowlist(tmp_path, monkeypatch):
    path = tmp_path / "input.csv"
    path.write_text("a,b\n1,2\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("unexpected field"))
    assert m.main([str(path), "--allow-column", "a"]) == 1

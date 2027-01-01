import io

import pytest
import forecast as m


@pytest.mark.parametrize("option", ["finite_columns", "grouped_by"])
@pytest.mark.parametrize("projection", [None, ["a"]])
def test_early_rejection(monkeypatch, option, projection):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid layout reached pandas")
    monkeypatch.setattr(m.pd, "read_csv", forbidden)
    name = "b" if projection else "missing"
    with pytest.raises(ValueError, match="present after mapping"):
        m._read_csv_input(io.StringIO("a,b\n1,2\n"), input_columns=projection, **{option: [name]})


def test_mapped_name():
    data = m._read_csv_input(io.StringIO("a,b\n1,2\n"), column_map={"a": "id"},
                    finite_columns=["id"], grouped_by=["id"])
    assert data["id"].tolist() == [1]

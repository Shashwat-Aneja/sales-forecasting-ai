import io

import pytest
import forecast as m


@pytest.mark.parametrize("bad", ["2023-02-29T00:00:00Z", "2024-01-01T24:00:00Z",
                                 "2024-02-01T01:02:03", "2024-01-01T01:02:03+00:60",
                                 "2024-01-01T01:02:03.1234567Z"])
def test_invalid(bad):
    with pytest.raises(ValueError, match="data row 1"):
        m._read_csv_input(io.StringIO(f"a,b\n{bad},1\n"), offset_timestamps=["a"])


def test_mapped_offset(tmp_path):
    path = tmp_path / "events.csv"
    values = ["2024-02-29T00:00:00.1Z", "2024-01-01T10:00:00+05:30"]
    path.write_text("a,b\n" + "".join(f"{v},1\n" for v in values))
    data = m._read_csv_input(path, column_map={"a":"when"}, offset_timestamps=["when"])
    assert data["when"].tolist() == values
    assert m.main([str(path), "--offset-timestamp", "b"]) == 1

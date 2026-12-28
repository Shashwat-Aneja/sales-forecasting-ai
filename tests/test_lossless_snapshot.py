import io

import pytest
import forecast as m


@pytest.mark.parametrize("limit", [{"max_bytes": 100}, {"expected_sha256": "a"*64}])
def test_ambiguous_text(limit):
    stream = io.StringIO("xxa,b\n1,\u301c\n")
    stream.seek(2)
    with pytest.raises(ValueError, match="round-trip"):
        m._read_csv_input(stream, encoding="cp932", **limit)
    assert stream.tell() == 2


def test_canonical_and_binary():
    data = "a,b\n1,\uff5e\n"
    for stream in [io.StringIO(data), io.BytesIO(data.encode("cp932"))]:
        assert m._read_csv_input(stream, encoding="cp932", max_bytes=20).iloc[0, 1] == "\uff5e"

import io

import pytest
import forecast as m


class ShortReader(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(size, 1))


def test_fragmented_snapshot_preserves_offset_and_exact_bytes():
    raw = "a,b\né,2\n".encode() * 2048
    source = ShortReader(b"prefix" + raw)
    source.seek(6)
    result = m._snapshot_csv_input(source, len(raw), "utf-8")
    assert source.tell() == 6
    assert result.read() == raw
    with pytest.raises(ValueError, match="byte limit"):
        m._snapshot_csv_input(source, len(raw) - 1, "utf-8")
    assert source.tell() == 6


def test_encoder_state_spans_fragmented_text():
    class Text(io.StringIO):
        def read(self, size=-1):
            return super().read(min(size, 1))

    data = "name,value\nΔ,9\n"
    raw = data.encode("utf-16")
    assert m._snapshot_csv_input(Text(data), len(raw), "utf-16").read() == raw

import io

import pytest
import forecast as m


class MinimalFeed:
    def __init__(self):
        self.raw = io.BytesIO(b"xxa,b\n1,2\n")
        self.raw.seek(2)
        self.read, self.seek, self.tell = self.raw.read, self.raw.seek, self.raw.tell


def test_protocol_error_preserves_source():
    source = MinimalFeed()
    with pytest.raises(ValueError, match="max_bytes"):
        m._read_csv_input(source)
    assert source.tell() == 2
    assert not source.raw.closed


def test_minimal_feed_can_use_bounded_snapshot():
    source = MinimalFeed()
    assert m._read_csv_input(source, max_bytes=8).iloc[0].tolist() == [1, 2]
    assert source.tell() == 2


def test_callable_protocol_is_required():
    source = MinimalFeed()
    source.readable = True
    with pytest.raises(ValueError, match="binary IO"):
        m._read_csv_input(source)

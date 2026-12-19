import io

import pytest
import forecast as m


@pytest.mark.parametrize("ending", ["\r", "\n", "\r\n"])
@pytest.mark.parametrize("size", [1, 3, 7, 65536])
def test_unicode_tail_is_delivered_exactly_once(ending, size, monkeypatch):
    class Short(io.StringIO):
        def read(self, n=-1):
            return super().read(min(n, size))

    tail = "東🌍,2" + ending + "β,3"
    source = Short("a,b" + ending + tail)
    received = []
    monkeypatch.setattr(m, "_validate_record_width", lambda lines, *a, **kw: received.extend(lines))
    assert m._reject_duplicate_headers(source) == ["a", "b"]
    assert "".join(received) == tail
    assert source.tell() == 0


def test_header_budget_limits_second_read_to_remaining_allowance():
    class Spy(io.StringIO):
        sizes = []

        def read(self, n=-1):
            self.sizes.append(n)
            return super().read(n)

    stream = Spy("x" * 100000)
    with pytest.raises(ValueError, match="header exceeds"):
        m._reject_duplicate_headers(stream, max_header_chars=65537)
    assert stream.sizes[-2:] == [65536, 2]

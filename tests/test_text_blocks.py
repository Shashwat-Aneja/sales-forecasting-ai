import io

import pytest
import forecast as m


@pytest.mark.parametrize("bad", [None, 0, b"", b"1,2", ["a"]])
@pytest.mark.parametrize("initial", ["", "a,b\n1,2\n"])
def test_invalid_blocks_restore_offset_before_pandas(initial, bad, monkeypatch):
    class Broken(io.StringIO):
        def read(self, size=-1):
            if size and self.tell() >= 2 + len(initial):
                return bad
            return super().read(size)

    source = Broken("xx" + initial)
    source.seek(2)
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("bad stream"))
    with pytest.raises(ValueError, match="text blocks"):
        m._read_csv_input(source)
    assert source.tell() == 2 and not source.closed


def test_oversized_block_is_rejected_before_scanning():
    class Oversized(io.StringIO):
        def read(self, size=-1):
            return super().read(size + 1 if size else 0)

    source = Oversized("a,b\n1,2\n")
    with pytest.raises(ValueError, match="requested block size"):
        m._read_csv_input(source, max_header_chars=4)
    assert source.tell() == 0


def test_short_reads_still_support_multiline_headers():
    class Short(io.StringIO):
        def read(self, size=-1):
            return super().read(min(size, 1))

    assert m._reject_duplicate_headers(Short('"a\nb",c\n1,2\n')) == ["a\nb", "c"]

import io

import pytest
import forecast as m


@pytest.mark.parametrize("size", [4095, 4096, 4097, 8192, 65536])
def test_exact_batch_and_unterminated_header(size):
    name = "é" * size
    stream = io.StringIO(name)
    assert m._reject_duplicate_headers(stream, max_header_chars=size) == [name]
    assert stream.tell() == 0
    with pytest.raises(ValueError, match="header exceeds"):
        m._reject_duplicate_headers(stream, max_header_chars=size - 1)


@pytest.mark.parametrize("ending", ["\r\n", "\r", "\n"])
def test_blank_prefix_and_quoted_header_across_batches(ending):
    label = "x" * 4094 + ending + "tail"
    raw = " " * 8192 + ending + '"' + label + '",b' + ending + "1,2"
    assert m._reject_duplicate_headers(io.StringIO(raw)) == [label, "b"]

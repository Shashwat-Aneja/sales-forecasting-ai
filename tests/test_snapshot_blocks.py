import io

import pytest
import forecast as m


@pytest.mark.parametrize("base,unit", [(io.BytesIO, b"x"), (io.StringIO, "x")])
def test_overread_rejected_before_copy(base, unit):
    class Overread(base):
        def read(self, size):
            return super().read(size + 1)

    source = Overread(unit * 65539)
    source.seek(2)
    with pytest.raises(ValueError, match="requested block size"):
        m._snapshot_csv_input(source, 70000, "utf-8")
    assert source.tell() == 2


def test_short_reads_still_supported():
    class Short(io.BytesIO):
        def read(self, size):
            return super().read(min(2, size))

    source = Short(b"abcdef")
    assert m._snapshot_csv_input(source, 6, "utf-8").read() == b"abcdef"
    assert source.tell() == 0

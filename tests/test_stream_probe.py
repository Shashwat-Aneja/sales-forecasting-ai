import io

import pytest
import forecast as m


@pytest.mark.parametrize("kind", [io.StringIO, io.BytesIO])
@pytest.mark.parametrize("result", [None, "x", b"", "raise"])
def test_failed_probe_restores_nonzero_offset(kind, result):
    class Broken(kind):
        def read(self, size=-1):
            if size == 0:
                super().read(1)
                if result == "raise":
                    raise ValueError("probe failed")
                return result
            return super().read(size)

    data = "xxa,b\n1,2\n"
    source = Broken(data if kind is io.StringIO else data.encode())
    source.seek(2)
    with pytest.raises(ValueError, match="probe failed|read"):
        m._read_csv_input(source)
    assert source.tell() == 2 and not source.closed


def test_decoder_setup_failure_restores_offset(monkeypatch):
    source = io.BytesIO(b"xxa,b\n1,2\n")
    source.seek(2)

    def fail(stream, **options):
        stream.read(1)
        raise OSError("decoder setup")

    monkeypatch.setattr(m.io, "TextIOWrapper", fail)
    with pytest.raises(OSError, match="decoder setup"):
        m._reject_duplicate_headers(source)
    assert source.tell() == 2 and not source.closed

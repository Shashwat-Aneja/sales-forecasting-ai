import io

import pytest
import forecast as m


@pytest.mark.parametrize("options", [{"chunksize": 10000}, {"iterator": True}, {"chunksize": 1, "iterator": True}])
def test_lazy_reads_rejected_before_open(options):
    with pytest.raises(ValueError, match="eager reading"):
        m._read_csv_input("missing.csv", **options)


def test_iterator_rejection_preserves_stream_and_skips_converters():
    source = io.StringIO("xxa,b\n1,2\n")
    source.seek(2)
    with pytest.raises(ValueError, match="eager reading"):
        m._read_csv_input(source, iterator=True, converters={"a": lambda v: pytest.fail("converter ran")})
    assert source.tell() == 2 and not source.closed


def test_eager_defaults_allow_bounded_reads_and_aliases():
    data = io.StringIO("a,b\n1,2\n3,4\n")
    frame = m._read_csv_input(data, iterator=False, chunksize=None, nrows=1, column_map={"a": "x"})
    assert frame.to_dict("records") == [{"x": 1, "b": 2}]

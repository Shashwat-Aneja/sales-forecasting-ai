import io

import pytest
import forecast as m


@pytest.mark.parametrize("key", ["dtype", "converters"])
@pytest.mark.parametrize("names", [("a", "c"), ("c", "a")])
def test_ambiguous_options_fail_before_open(key, names):
    values = dict(zip(names, [str, int]))
    with pytest.raises(ValueError, match="Conflicting " + key):
        m._read_csv_input("missing.csv", column_map={"a": "c"}, **{key: values})
    assert list(values) == list(names)


def test_swapped_aliases_remain_distinct_and_caller_options_survive():
    converters = {"b": lambda v: "B" + v, "a": lambda v: "A" + v}
    result = m._read_csv_input(io.StringIO("a,b\n1,2\n"), column_map={"a": "b", "b": "a"},
                      converters=converters)
    assert result.iloc[0].tolist() == ["B1", "A2"]
    assert converters["b"]("3") == "B3"


def test_positional_converter_stays_positional():
    result = m._read_csv_input(io.StringIO("a,b\n1,002\n"), column_map={"a": "c"}, converters={1: str})
    assert result.iloc[0, 1] == "002"

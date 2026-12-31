import io

import pytest
import forecast as m


@pytest.mark.parametrize("bad", ["inf", "-inf", "NaN", "True", "1e999", "oops", " "])
def test_bad_value(bad):
    with pytest.raises(ValueError, match="finite"):
        m._read_csv_input(io.StringIO(f"a,b\n{bad},0\n"), finite_columns=["a"])


def test_mapping_preserves_text(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n001,inf\n")
    data = m._read_csv_input(path, column_map={"a": "value"}, finite_columns=["value"], text_columns=["value"])
    assert data["value"][0] == "001"
    assert m.main([str(path), "--finite-column", "b"]) == 1

@pytest.mark.parametrize("kind", ["bool", "complex", "array"])
def test_mixed_converter_cannot_coerce_nonreal_measurement(kind):
    import numpy as np

    bad = {"bool": np.bool_(True), "complex": np.complex64(2+3j),
           "array": np.array([2.5])}[kind]
    with pytest.raises(ValueError, match="finite number"):
        m._read_csv_input(io.StringIO("a,b\n1,2\n3,4\n"),
                          converters={"a": lambda v: bad if v == "1" else "2"},
                          finite_columns=["a"])


def test_mixed_converter_accepts_real_scalar_measurements():
    import numpy as np

    data = m._read_csv_input(io.StringIO("a,b\n1,2\n3,4\n"),
                             converters={"a": lambda v: np.float32(1.25) if v == "1" else "2"},
                             finite_columns=["a"])
    assert data["a"].tolist() == [1.25, "2"]

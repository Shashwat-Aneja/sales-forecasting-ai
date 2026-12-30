import io

import pytest
import forecast as m


def test_recover_neighboring_floats(tmp_path):
    path = tmp_path / "numbers.csv"
    path.write_text("a,b\n0.12345678901234567,1\n0.12345678901234561,2\n")
    data = m._read_csv_input(path, round_trip_floats=True, unique_by=["a"])
    assert data["a"].tolist() == [float("0.12345678901234567"), float("0.12345678901234561")]


def test_decimal_comma():
    data = m._read_csv_input(io.StringIO("a;b\n0,12345678901234567;2\n"), delimiter=";",
                    decimal=",", round_trip_floats=True)
    assert data["a"][0] == float("0.12345678901234567")


def test_bad_option():
    with pytest.raises(ValueError, match="round_trip_floats"):
        m._read_csv_input("missing.csv", round_trip_floats="true")

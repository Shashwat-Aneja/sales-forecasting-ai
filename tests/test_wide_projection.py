import io

import pytest
import forecast as m


def test_wide_projection_uses_bounded_name_comparisons(monkeypatch):
    class Name(str):
        comparisons = 0
        __hash__ = str.__hash__

        def __eq__(self, other):
            Name.comparisons += 1
            return super().__eq__(other)

    names = [Name(f"col{i}") for i in range(512)]
    source = io.StringIO(",".join(names) + "\n")
    monkeypatch.setattr(m.pd, "read_csv", lambda *a, **kw: pytest.fail("invalid mapping"))
    with pytest.raises(ValueError, match="mapped source"):
        m._read_csv_input(source, input_columns=names[::-1], column_map={"missing": "id"})
    assert Name.comparisons < 10 * len(names)


def test_projection_keeps_source_order_and_allows_reusing_removed_label():
    source = io.StringIO("extra,b,a\n0,2,1\n")
    result = m._read_csv_input(source, input_columns=["a", "b"], column_map={"b": "extra"})
    assert result.columns.tolist() == ["extra", "a"]
    assert result.iloc[0].tolist() == [2, 1]

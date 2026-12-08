from types import SimpleNamespace

from ui.projection.study_projection import _flatten_result_value


class _Flat:
    def __init__(self, values):
        self._values = values

    def __getitem__(self, index):
        return self._values[index]


class _ArrayLike:
    shape = (100000, 4)
    dtype = "float64"
    size = 400000
    device = None

    def __init__(self):
        self.flat = _Flat(range(400000))
        self.tolist_called = False

    def tolist(self):
        self.tolist_called = True
        raise AssertionError("full array conversion must not occur")


class _DeviceArrayLike(_ArrayLike):
    device = SimpleNamespace(type="cuda")

    @property
    def flat(self):
        raise AssertionError("GPU array indexing would cause an implicit device transfer")

    @flat.setter
    def flat(self, value):
        pass


def test_array_summary_does_not_materialize_full_cpu_array():
    value = _ArrayLike()
    lines = _flatten_result_value(value)
    assert len(lines) == 1
    assert "shape=(100000, 4)" in lines[0]
    assert "size=400000" in lines[0]
    assert "preview=('0', '1', '2', '3', '4', '5')" in lines[0]
    assert value.tolist_called is False


def test_array_summary_does_not_index_device_resident_array():
    value = _DeviceArrayLike()
    lines = _flatten_result_value(value)
    assert len(lines) == 1
    assert "shape=(100000, 4)" in lines[0]
    assert "size=400000" in lines[0]
    assert "preview=" not in lines[0]
    assert value.tolist_called is False


def test_array_summary_respects_recursive_output_budget():
    value = {"large": _ArrayLike(), "later": "not rendered"}
    lines = _flatten_result_value(value, budget=[2])
    assert len(lines) == 1
    assert "shape=(100000, 4)" in lines[0]
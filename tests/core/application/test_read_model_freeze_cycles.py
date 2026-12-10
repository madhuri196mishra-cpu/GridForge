import pytest

from core.application.read_models import _freeze


def test_freeze_rejects_self_referential_mapping():
    value = {}
    value["self"] = value

    with pytest.raises(ValueError, match="cyclic values"):
        _freeze(value)


def test_freeze_rejects_nested_list_cycle():
    value = []
    value.append({"nested": value})

    with pytest.raises(ValueError, match="cyclic values"):
        _freeze(value)


def test_freeze_accepts_repeated_non_cyclic_child_references():
    shared = {"engineering": {"unit": "kV"}}

    frozen = _freeze({"left": shared, "right": shared})

    assert frozen["left"]["engineering"]["unit"] == "kV"
    assert frozen["right"]["engineering"]["unit"] == "kV"
    assert frozen["left"] is not shared
    assert frozen["right"] is not shared

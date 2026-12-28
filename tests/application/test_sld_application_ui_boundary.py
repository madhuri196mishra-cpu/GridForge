"""Architecture regression for the SLD Application/UI dependency boundary."""

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_application_sld_service_does_not_import_ui_models():
    service = ROOT / "core" / "application" / "services" / "sld_service.py"
    value_types = ROOT / "core" / "application" / "sld_presentation_types.py"

    for path in (service, value_types):
        forbidden = sorted(
            module for module in _imported_modules(path)
            if module == "ui" or module.startswith("ui.")
        )
        assert not forbidden, f"{path.relative_to(ROOT)} imports UI modules: {forbidden}"


def test_ui_sld_model_reexports_application_owned_value_types():
    model = ROOT / "ui" / "sld" / "sld_model.py"
    modules = _imported_modules(model)

    assert "core.application.sld_presentation_types" in modules

"""Rules from the plan that apply to the code itself."""

import ast
import re

from conftest import SOURCE

CODE = [p for p in (SOURCE / "billdesk").rglob("*") if p.suffix in {".py", ".js", ".html", ".css"}]


def test_no_bill_id_in_the_code():
    for path in CODE:
        assert not re.search(r"(?:IESCO|KESC|LESCO)_\d{4}", path.read_text(encoding="utf-8")), path


def test_value_modules_do_not_import_network_or_storage():
    for name in ("parsing", "models", "normalise", "level1", "checks", "calculators"):
        tree = ast.parse((SOURCE / "billdesk" / f"{name}.py").read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        assert not imported & {"model_client", "store", "web", "reader", "assistant", "images", "ocr"}, name


def test_labels_hold_no_identifiers():
    for path in (SOURCE / "labels").glob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\d{10,}|\d{5}-\d{7}-\d|\b[A-Z0-9]{1,3}-\d{5,8}\b", text), path

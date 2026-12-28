"""Rules from the plan that apply to the code itself."""

import ast
import json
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


def test_no_bill_value_in_the_code():
    """Nothing printed on a labelled bill may appear in the code, not even in a comment: amounts, readings and
    dates anywhere, and tariff codes in the local reading rules."""
    values = set()

    def collect(node, name=""):
        if isinstance(node, dict):
            for key, child in node.items():
                collect(child, key)
        elif isinstance(node, list):
            for child in node:
                collect(child, name)
        elif isinstance(node, str) and name not in ("provider", "label", "type", "customer_type", "net_metering_words"):
            plain = node.strip("-").removesuffix("CR")
            if len(re.sub(r"\D", "", plain)) >= 4 or name.endswith(("date", "month")):
                values.update({plain, plain.replace(",", "")})
    for path in (SOURCE / "labels").glob("*.json"):
        collect(json.loads(path.read_text(encoding="utf-8")))
    values = {v for v in values if re.search(r"\d", v)}
    tariffs = {json.loads(p.read_text(encoding="utf-8"))["tariff"] for p in (SOURCE / "labels").glob("*.json")}
    assert len(values) > 100
    for path in CODE:
        text = path.read_text(encoding="utf-8")
        local = path.parent.name == "extract" or path.name in ("layout.py", "local_reader.py", "ocr.py")
        for value in values | (tariffs if local else set()):
            assert not re.search(rf"(?<![\w.,]){re.escape(value)}(?![\w])", text), f"{path.name}: {value}"


def test_local_rules_do_not_import_network_or_storage():
    for path in [*(SOURCE / "billdesk" / "extract").glob("*.py"), SOURCE / "billdesk" / "layout.py",
                 SOURCE / "billdesk" / "local_reader.py"]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        imported |= {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        assert not imported & {"model_client", "store", "web", "assistant", "requests", "genai", "google"}, path

import csv
import json

import pytest
from conftest import BILLS, KE_BILL, LABELS, FakeClient, picture, raw

from billdesk import batch
from billdesk.assistant import Assistant
from billdesk.calculators import STANDARD_QUESTIONS
from billdesk.errors import BillDeskError, BillImageError, ModelError
from billdesk.reader import BillReader


def read(settings, *responses):
    client = FakeClient(*responses)
    return BillReader(client, settings).read(picture()), client


def test_agreement_needs_two_calls(settings):
    reading, client = read(settings, raw(KE_BILL), raw(KE_BILL))
    assert [c["model"] for c in client.calls] == [settings.model, settings.second_model]
    assert reading.disagreed == reading.unsettled == []


def test_disagreement_asks_again_without_giving_the_values(settings):
    reading, client = read(settings, raw(KE_BILL), raw(KE_BILL, arrears="98765"), raw(KE_BILL))
    third = client.calls[2]
    assert "- arrears" in third["prompt"] and "98765" not in third["prompt"] and "0.53" not in third["prompt"]
    assert len(third["images"]) == 8
    assert reading.disagreed == ["arrears"] and reading.unsettled == []


def test_a_wrong_sum_read_twice_is_kept(settings):
    reading, _ = read(settings, raw(KE_BILL, current_bill="1"), raw(KE_BILL, current_bill="1"))
    assert reading.record.current_bill == 1


def test_not_a_bill(settings):
    blank = raw(KE_BILL, bill_month=None, due_date=None, current_bill=None, payable_within_due_date=None,
                units_consumed=None)
    with pytest.raises(BillImageError, match="No bill details"):
        read(settings, blank)


# ---- CSV files ----

@pytest.fixture
def folders(tmp_path):
    bills, templates, output = (tmp_path / n for n in ("bills", "templates", "output"))
    bills.mkdir()
    templates.mkdir()
    for bill_id in BILLS:
        (bills / f"{bill_id}.png").write_bytes(picture())
    write(templates / "level1.csv", batch.LEVEL1_COLUMNS, [[b, ""] for b in BILLS])
    write(templates / "level2.csv", batch.LEVEL2_COLUMNS,
          [[b, q, text, ""] for b in BILLS for q, (_, text) in STANDARD_QUESTIONS.items()])
    return bills, templates, output


def write(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([columns, *rows])


def rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.reader(file))


def generate(settings, folders, responses=None):
    client = FakeClient(*(responses or [raw(b) for b in BILLS for _ in range(2)]))
    return batch.run(*folders, BillReader(client, settings), Assistant(client, settings), settings, say=lambda _: None)


def test_run_writes_both_files(settings, folders):
    assert generate(settings, folders) == []
    level1, level2 = rows(folders[2] / "level1.csv"), rows(folders[2] / "level2.csv")
    assert len(level1) == 6 and len(level2) == 61
    assert [r[0] for r in level1[1:]] == BILLS
    assert json.loads(level1[1][1])["provider"] == "IESCO"
    assert all(r[3] for r in level2)
    assert not list(folders[2].glob("*.tmp"))


def test_a_failed_bill_writes_nothing_and_is_named(settings, folders):
    responses = [raw(BILLS[0]), raw(BILLS[0]), ModelError("busy")] + [raw(b) for b in BILLS[2:] for _ in range(2)]
    with pytest.raises(BillDeskError, match=f"{BILLS[1]}: busy"):
        generate(settings, folders, responses)
    assert not folders[2].exists()


def test_missing_image_is_named(settings, folders):
    (folders[0] / f"{BILLS[0]}.png").unlink()
    with pytest.raises(BillDeskError, match=f"{BILLS[0]}: no PNG or JPG"):
        generate(settings, folders, [raw(b) for b in BILLS[1:] for _ in range(2)])


@pytest.mark.parametrize("name, change, problem", [
    ("level1.csv", lambda r: r.pop(), "4 rows, expected 5"),
    ("level1.csv", lambda r: r[1].__setitem__(1, "{broken"), "isn't valid JSON"),
    ("level1.csv", lambda r: r[1].__setitem__(1, '{"provider":"KE"}'), "18 fields"),
    ("level1.csv", lambda r: r[1].__setitem__(1, ""), "json is empty"),
    ("level2.csv", lambda r: r[3].__setitem__(3, " "), "answer is empty"),
    ("level2.csv", lambda r: r[3].__setitem__(2, "Another question?"), "question differs"),
    ("level2.csv", lambda r: r.insert(1, r.pop(2)), "question_id"),
    ("level2.csv", lambda r: r[0].__setitem__(3, "reply"), "must have the columns"),
])
def test_format_check_catches(settings, folders, name, change, problem):
    generate(settings, folders)
    path = folders[2] / name
    table = rows(path)
    change(table)
    write(path, table[0], table[1:])
    assert any(problem in p for p in batch.validate(folders[1], folders[2]))


def test_score_counts_wrong_values(settings, folders):
    responses = [raw(b) for b in BILLS for _ in range(2)]
    wrong = raw(BILLS[0], tariff="B-2")
    wrong.history[0].units = "21"
    responses[:2] = [wrong, wrong]
    said = []
    result = batch.score(folders[0], LABELS, BillReader(FakeClient(*responses), settings), settings, said.append)
    assert result[:2] == (89, 90) and result[3] - result[2] == 1
    assert any("tariff" in line for line in said)

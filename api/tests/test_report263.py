import pytest

from task263 import render, snapshot


def test_report():
    html = render(snapshot())
    for value in (
        "38.57%",
        "−3,482,478.10",
        "−402",
        "+116.78",
        "−840,968.90",
        "−3,554,767.88",
        "+72,289.78",
        "430",
        "25",
    ):
        assert value in html
    assert html.count("<tr>") == 17
    assert "https://" not in html and "<script" not in html


@pytest.mark.parametrize("field", ["orders", "gross", "returns", "aov", "net"])
def test_reject_stale_snapshot(field):
    data = snapshot()
    data["stores"]["11"]["2026-10"][field] += 1
    with pytest.raises(ValueError):
        render(data)

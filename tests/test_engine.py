import pytest

from taxengine import calculate, compare, load_rules


@pytest.mark.parametrize(("employment", "liability"), [
    (1_800_000, 0),
    (2_400_000, 36_000),
    (3_000_000, 96_000),
    (5_000_000, 672_000),
])
def test_employment_liability(employment, liability):
    assert calculate({"employment": employment})["liability"] == liability


def test_employment_interest_withholding():
    result = calculate({"employment": 2_400_000, "apit": 30_000, "interest": 300_000, "ait": 15_000})
    assert result["liability"] == 54_000
    assert result["withheld"] == 45_000
    assert result["status"] == "Balance payable"
    assert result["difference"] == 9_000
    assert result["reconciliation_amount"] == 9_000


def test_employment_and_freelance():
    result = calculate({"employment": 2_400_000, "freelance": 1_000_000, "apit": 36_000})
    assert result["liability"] == 186_000
    assert result["status"] == "Balance payable"
    assert result["difference"] == 150_000
    assert result["effective_rate"] == 5.47
    assert result["take_home"] == 3_214_000


def test_refund_due():
    result = calculate({"employment": 2_400_000, "apit": 50_000})
    assert result["status"] == "Refund due"
    assert result["difference"] == -14_000
    assert result["reconciliation_amount"] == 14_000


@pytest.mark.parametrize("value", ["-0.01", -1, "NaN", "Infinity", "1.001", "broken"])
def test_rejects_invalid_amounts(value):
    with pytest.raises(ValueError):
        calculate({"employment": value})


def test_scenarios_match_individual_calculations():
    scenarios = [
        {"employment": 2_400_000},
        {"employment": 2_400_000, "freelance": 1_000_000},
        {"employment": 3_000_000},
    ]
    assert compare(scenarios, "2025/26") == [calculate(inputs, "2025/26") for inputs in scenarios]


@pytest.mark.parametrize("count", [0, 4])
def test_comparison_range(count):
    with pytest.raises(ValueError):
        compare([{}] * count)


def test_only_ordinary_income_receives_relief():
    result = calculate({"employment": 50_000, "freelance": "10.00", "freelance_withheld": "1.50"})
    assert result["relief_applied"] == 50_000
    assert result["freelance_tax"] == result["withheld"] == 2
    assert result["status"] == "Settled"
    assert result["difference"] == 0


def test_slab_rows_add_up_and_zero_effective_rate():
    result = calculate({"employment": 5_000_000})
    assert [row["tax"] for row in result["slabs"]] == [60_000, 90_000, 120_000, 150_000, 252_000]
    assert sum(row["tax"] for row in result["slabs"]) == result["ordinary_tax"]
    assert calculate({})["effective_rate"] == 0


def test_unsupported_year():
    with pytest.raises(ValueError):
        load_rules("../2025_26")

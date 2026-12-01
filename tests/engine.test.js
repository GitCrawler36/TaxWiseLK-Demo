import assert from "node:assert/strict";
import test from "node:test";
import { calculate, compare, comparisonModel, loadRules } from "../docs/engine.js";

for (const [employment, liability] of [[1_800_000, 0], [2_400_000, 36_000], [3_000_000, 96_000], [5_000_000, 672_000]]) {
  test("employment liability at " + employment, () => {
    assert.equal(calculate({ employment }).liability, liability);
  });
}

test("employment, interest and withholding", () => {
  const result = calculate({ employment: 2_400_000, apit: 30_000, interest: 300_000, ait: 15_000 });
  assert.equal(result.liability, 54_000);
  assert.equal(result.withheld, 45_000);
  assert.equal(result.status, "Balance payable");
  assert.equal(result.difference, 9_000);
  assert.equal(result.reconciliation_amount, 9_000);
});

test("employment and freelance", () => {
  const result = calculate({ employment: 2_400_000, freelance: 1_000_000, apit: 36_000 });
  assert.equal(result.liability, 186_000);
  assert.equal(result.status, "Balance payable");
  assert.equal(result.difference, 150_000);
  assert.equal(result.effective_rate, 5.47);
  assert.equal(result.take_home, 3_214_000);
});

test("refund due", () => {
  const result = calculate({ employment: 2_400_000, apit: 50_000 });
  assert.equal(result.status, "Refund due");
  assert.equal(result.difference, -14_000);
  assert.equal(result.reconciliation_amount, 14_000);
});

for (const value of ["-0.01", -1, "NaN", "Infinity", "1.001", "broken"]) {
  test("rejects invalid amount " + JSON.stringify(value), () => {
    assert.throws(() => calculate({ employment: value }), RangeError);
  });
}

test("rejects nonnumeric objects and booleans", () => {
  for (const value of [[2400000], true, null]) {
    assert.throws(() => calculate({ employment: value }), RangeError);
  }
});

const scenarios = [
  { employment: 2_400_000 },
  { employment: 2_400_000, freelance: 1_000_000 },
  { employment: 3_000_000 },
];

test("engine comparison matches individual calculations", () => {
  assert.deepEqual(compare(scenarios, "2025/26"), scenarios.map((inputs) => calculate(inputs, "2025/26")));
});

for (const count of [0, 4]) {
  test("comparison rejects " + count + " scenarios", () => {
    assert.throws(() => compare(Array.from({ length: count }, () => ({}))), RangeError);
  });
}

test("only ordinary income receives relief", () => {
  const result = calculate({ employment: 50_000, freelance: "10.00", freelance_withheld: "1.50" });
  assert.equal(result.relief_applied, 50_000);
  assert.equal(result.freelance_tax, 2);
  assert.equal(result.withheld, 2);
  assert.equal(result.status, "Settled");
  assert.equal(result.difference, 0);
});

test("slab rows add up and zero income has a zero effective rate", () => {
  const result = calculate({ employment: 5_000_000 });
  const amounts = result.slabs.map((row) => row.tax);
  assert.deepEqual(amounts, [60_000, 90_000, 120_000, 150_000, 252_000]);
  assert.equal(amounts.reduce((a, b) => a + b), result.ordinary_tax);
  assert.equal(calculate({}).effective_rate, 0);
});

test("unsupported year", () => {
  assert.throws(() => loadRules("../2025_26"), RangeError);
});

test("compare page model uses the full engine result for each active form", () => {
  const forms = scenarios.map((amounts) => ({ label: "", amounts }));
  const blank = { label: "", amounts: { employment: "", apit: "" } };
  const comparison = comparisonModel(forms, "2025/26");
  assert.deepEqual(comparison.scenarios.map(({ result }) => result),
    scenarios.map((inputs) => calculate(inputs, "2025/26")));
  assert.deepEqual(comparisonModel([forms[0], blank, forms[2]], "2025/26").scenarios.map(({ label }) => label),
    ["Scenario 1", "Scenario 2"]);
});

test("rounds summed withholding once and handles exact cent boundaries", () => {
  const result = calculate({ employment: "2800025.00", apit: ".25", ait: ".25" });
  assert.equal(result.slabs[1].tax, 5);
  assert.equal(result.withheld, 1);
  assert.equal(calculate({ freelance: "1.50" }).take_home, 2);
  assert.equal(calculate({ employment: "999999999999.99" }).inputs.employment, 999_999_999_999.99);
  assert.throws(() => calculate({ employment: "1000000000000.00" }), RangeError);
});

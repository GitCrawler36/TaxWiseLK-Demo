import { RULES } from "./rules.js";

export const FIELDS = {
  employment: "Employment income",
  interest: "Bank interest",
  freelance: "Foreign-currency freelance income",
  apit: "APIT withheld",
  ait: "AIT withheld",
  freelance_withheld: "Freelance tax withheld",
};

export const SOURCES = [
  ["employment", "apit", "Employment"],
  ["interest", "ait", "Bank interest"],
  ["freelance", "freelance_withheld", "Foreign-currency freelance"],
];

export const years = () => Object.keys(RULES).sort().reverse();

export function loadRules(year) {
  if (!Object.hasOwn(RULES, year)) {
    throw new RangeError("Choose a supported year of assessment.");
  }
  return RULES[year];
}

function asciiDigit(character) {
  let first = character.codePointAt(0);
  while (/\p{Nd}/u.test(String.fromCodePoint(first - 1))) first -= 1;
  return String((character.codePointAt(0) - first) % 10);
}

function parseAmount(value, label) {
  // Parse the decimal spelling before any Number conversion to preserve exact cents.
  const decimal = ["string", "number", "bigint"].includes(typeof value) ? String(value) : "";
  const text = decimal.trim().replaceAll("_", "").replace(/\p{Nd}/gu, asciiDigit);
  const match = /^([+-]?)(?:(\d+)(?:\.(\d*))?|\.(\d+))(?:[eE]([+-]?\d+))?$/.exec(text);
  if (match) {
    const [, sign, whole = "", fraction, fractionOnly = "", exponent = "0"] = match;
    const decimals = fraction ?? fractionOnly;
    const significant = (whole + decimals).replace(/^0+/, "");
    if (!significant) return 0n;
    const digits = significant.replace(/0+$/, "");
    const scale = BigInt(exponent) + BigInt(2 - decimals.length + significant.length - digits.length);
    if (sign !== "-" && scale >= 0n && BigInt(digits.length) + scale <= 14n) {
      return BigInt(digits) * 10n ** scale;
    }
  }
  throw new RangeError(label + " must be a nonnegative amount with up to two decimal places.");
}

function halfUp(numerator, denominator) {
  if (numerator < 0n) return -halfUp(-numerator, denominator);
  return (numerator + denominator / 2n) / denominator;
}

const asRupees = (cents) => Number(cents) / 100;
const min = (left, right) => left < right ? left : right;

export function calculate(incomes, year = "2025/26") {
  const rules = loadRules(year);
  const amounts = Object.fromEntries(Object.entries(FIELDS).map(([key, label]) =>
    [key, parseAmount(Object.hasOwn(incomes, key) ? incomes[key] : 0, label)]));
  const ordinaryIncome = amounts.employment + amounts.interest;
  const relief = min(ordinaryIncome, BigInt(rules.personal_relief) * 100n);
  const taxableOrdinary = ordinaryIncome - relief;
  let remaining = taxableOrdinary;
  const slabs = rules.ordinary_slabs.map(({ width, rate }) => {
    const taxable = width === null ? remaining : min(remaining, BigInt(width) * 100n);
    remaining -= taxable;
    return { width, taxable: asRupees(taxable), rate, tax: Number(halfUp(taxable * BigInt(rate), 10000n)) };
  });
  const ordinaryTax = slabs.reduce((total, row) => total + row.tax, 0);
  const freelanceTax = Number(halfUp(amounts.freelance * BigInt(rules.freelance_rate), 10000n));
  const liability = ordinaryTax + freelanceTax;
  const withheld = Number(halfUp(SOURCES.reduce((total, [, key]) => total + amounts[key], 0n), 100n));
  const difference = liability - withheld;
  const totalIncome = ordinaryIncome + amounts.freelance;
  const effectiveRate = totalIncome === 0n ? 0 : Number(halfUp(BigInt(liability) * 1000000n, totalIncome)) / 100;
  return {
    year,
    inputs: Object.fromEntries(Object.entries(amounts).map(([key, value]) => [key, asRupees(value)])),
    total_income: asRupees(totalIncome),
    ordinary_income: asRupees(ordinaryIncome),
    personal_relief: rules.personal_relief,
    relief_applied: asRupees(relief),
    taxable_ordinary: asRupees(taxableOrdinary),
    slabs,
    ordinary_tax: ordinaryTax,
    freelance_rate: rules.freelance_rate,
    freelance_tax: freelanceTax,
    liability,
    withheld,
    difference,
    reconciliation_amount: Math.abs(difference),
    status: difference > 0 ? "Balance payable" : difference < 0 ? "Refund due" : "Settled",
    effective_rate: effectiveRate,
    take_home: Number(halfUp(totalIncome - BigInt(liability) * 100n, 100n)),
  };
}

export function compare(scenarios, year = "2025/26") {
  if (scenarios.length < 1 || scenarios.length > 3) {
    throw new RangeError("Enter between one and three scenarios.");
  }
  return scenarios.map((inputs) => calculate(inputs, year));
}

export function blanksAsZero(amounts) {
  return Object.fromEntries(Object.entries(amounts).map(([key, value]) =>
    [key, typeof value === "string" && !value.trim() ? "0" : value]));
}

export function comparisonModel(scenarios, year) {
  const active = scenarios.filter(({ label, amounts }, index) =>
    index === 0 || label.trim() || Object.values(amounts).some((value) => String(value).trim()));
  const results = compare(active.map(({ amounts }) => blanksAsZero(amounts)), year);
  return {
    year,
    scenarios: active.map(({ label, amounts }, index) => ({
      label: label.trim() || "Scenario " + (index + 1),
      amounts,
      result: results[index],
    })),
  };
}

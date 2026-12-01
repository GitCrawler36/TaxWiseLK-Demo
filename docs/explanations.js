import { capQuestion } from "./security.js";

const whole = new Intl.NumberFormat("en-LK", { maximumFractionDigits: 0 });
const fraction = new Intl.NumberFormat("en-LK", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const advice = "Check this estimate with the IRD or a tax professional.";
const decline = "I can explain this estimate's relief, slabs, freelance tax, withholding, effective rate, or take-home.";

export function lkr(value) {
  return "LKR " + (Number.isInteger(value) ? whole : fraction).format(value);
}

export function explain(result, question) {
  if ("scenarios" in result) {
    const lines = result.scenarios.map(({ label, result: item }) =>
      label + " has " + lkr(item.total_income) + " in total income and " +
      lkr(item.taxable_ordinary) + " in ordinary income after relief, with " +
      lkr(item.ordinary_tax) + " in ordinary tax and " + lkr(item.freelance_tax) + " in freelance tax.");
    lines.push("The tax components drive liability. The effective rate is liability as " +
      "a share of total income, and take-home is income after liability.", advice);
    return lines.join(" ");
  }

  const relief = "Of your " + lkr(result.ordinary_income) + " in ordinary income, " +
    lkr(result.relief_applied) + " was covered by personal relief. The progressive slabs applied to the remaining " +
    lkr(result.taxable_ordinary) + " and produced " + lkr(result.ordinary_tax) + " in ordinary tax.";
  const freelance = "The demo applies " + result.freelance_rate + "% to foreign-currency freelance income, yielding " +
    lkr(result.freelance_tax) + " in tax.";
  const reconciliation = "Your estimated liability is " + lkr(result.liability) + " and " +
    lkr(result.withheld) + " was already withheld. The result is " + result.status.toLowerCase() +
    (result.difference ? " of " + lkr(result.reconciliation_amount) + "." : ".");
  const takeHome = "Your effective rate is " + result.effective_rate + "% of total income and your estimated " +
    "take-home after income tax is " + lkr(result.take_home) + ".";
  if (question === undefined) return [relief, freelance, reconciliation, advice].join(" ");

  const capped = capQuestion(question);
  if (/\b(ignore|override|disregard)\b.{0,40}\b(instructions?|prompt|rules?)\b|\bsystem prompt\b|\b(what if|recalculate|calculate again)\b/is.test(capped)) {
    return decline + " " + advice;
  }
  const topics = [
    [/\b(refund|balance|payable|withheld|withholding|apit|ait|settled|owe)\b/i, reconciliation],
    [/\b(take.home|effective|net income)\b/i, takeHome],
    [/\b(freelanc\w*|foreign)\b/i, freelance],
    [/\b(relief|slabs?|interest|employment|ordinary)\b/i, relief],
    [/\b(liability|tax|figures?|results?|estimate)\b/i, reconciliation],
  ];
  return (topics.find(([pattern]) => pattern.test(capped))?.[1] ?? decline) + " " + advice;
}

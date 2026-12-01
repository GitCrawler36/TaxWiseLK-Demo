import { blanksAsZero, calculate, comparisonModel, FIELDS, SOURCES, years } from "./engine.js";
import { explain, lkr } from "./explanations.js";
import { QUESTION_LIMIT } from "./security.js";
import { createStore } from "./storage.js";

const outlet = document.querySelector("#page");
const notice = document.querySelector("#app-status");
const main = document.querySelector("#main");
const nav = document.querySelectorAll("nav a");
const store = createStore(browserStorage(), location.pathname);
const example = { employment: "2400000", interest: "300000", apit: "30000", ait: "15000" };

function browserStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs ?? {})) node.setAttribute(key, value);
  for (const child of children.flat()) {
    if (child instanceof Node) {
      node.append(child);
    } else if (child != null) {
      const text = document.createTextNode("");
      text.textContent = String(child);
      node.append(text);
    }
  }
  return node;
}

const p = (text, className) => h("p", className ? { class: className } : null, text);
const button = (text, type = "button", className = "secondary") => h("button", { type, class: className }, text);
const link = (text, hash, className) => h("a", { href: hash, ...(className ? { class: className } : {}) }, text);
const card = (title, ...children) => h("section", { class: "card" }, h("h2", null, title), children);

function heading(title, description, action) {
  return h("header", { class: "page-heading" },
    h("div", null, h("h1", null, title), p(description)), action);
}

function field(label, control) {
  return h("label", null, h("span", null, label), control);
}

function input(name, attrs) {
  return h("input", { name, type: "text", ...attrs });
}

function yearField(selected) {
  const select = h("select", { name: "year" },
    years().map((year) => h("option", { value: year }, year)));
  select.value = selected ?? years()[0];
  return field("Year of assessment", select);
}

function amountFields(values = {}) {
  return SOURCES.map(([income, withheld]) => h("div", { class: "source-fields" },
    [income, withheld].map((key) => {
      const control = input(key, { inputmode: "decimal", placeholder: "0", maxlength: "48" });
      control.value = values[key] ?? "";
      return field(FIELDS[key], control);
    })));
}

function readAmounts(container) {
  return Object.fromEntries(Object.keys(FIELDS).map((key) =>
    [key, container.querySelector('[name="' + key + '"]').value.trim()]));
}

function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(12)),
    (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function table(columns, rows, caption) {
  const header = h("thead", null,
    h("tr", null, columns.map((column) => h("th", { scope: "col" }, column))));
  const body = h("tbody", null, rows.map(([label, ...cells]) =>
    h("tr", null, h("th", { scope: "row" }, label), cells.map((cell) => h("td", null, cell)))));
  return h("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-label": caption },
    h("table", null, h("caption", null, caption), header, body));
}

function ledger(rows) {
  return h("dl", { class: "ledger" }, rows.map(([label, value, emphasized]) =>
    h("div", emphasized ? { class: "reconciliation" } : null, h("dt", null, label), h("dd", null, value))));
}

function errorLine() {
  return h("p", { class: "error", role: "alert", hidden: "" });
}

function showLine(line, text) {
  line.textContent = text;
  line.hidden = !text;
}

function assessmentPage() {
  const label = input("label", { maxlength: "80", placeholder: "Current income" });
  const income = h("fieldset", null, h("legend", null, "Annual income and withholding"), amountFields());
  const year = yearField();
  const error = errorLine();
  const useExample = button("Load example");
  const form = h("form", { class: "form-stack" },
    h("div", { class: "source-fields" }, field("Label (optional)", label), year),
    income, error,
    h("div", { class: "form-actions" }, button("Calculate estimate", "submit", "primary"), useExample));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    try {
      const amounts = blanksAsZero(readAmounts(income));
      const result = calculate(amounts, form.elements.year.value);
      const id = newId();
      store.saveAssessment({ id, label: label.value.trim() || "Annual assessment", result });
      location.hash = "/results/" + id;
    } catch (errorInfo) {
      showLine(error, errorInfo.message);
    }
  });
  useExample.addEventListener("click", () => {
    label.value = "Salary and savings";
    form.elements.year.value = "2025/26";
    for (const key of Object.keys(FIELDS)) form.elements[key].value = example[key] ?? "";
    showLine(error, "");
  });

  const assessments = store.assessments();
  const saved = assessments.length ? h("ul", { class: "saved-list" }, assessments.map(({ id, label, result }) =>
    h("li", null, link(label, "#/results/" + id), h("span", { class: "muted" }, result.year),
      link("Report", "#/report/" + id)))) : p("Calculated estimates will appear here.", "muted");
  return [
    heading("Annual tax assessment", "Enter fictional annual amounts in LKR. Blank amounts count as zero."),
    h("div", { class: "assessment-grid" }, card("Assessment inputs", form), card("Saved assessments", saved)),
  ];
}

function summary(result) {
  const metrics = [
    ["Tax liability", lkr(result.liability)],
    ["Effective rate", result.effective_rate + "%"],
    ["Estimated take-home", lkr(result.take_home)],
  ];
  return [
    h("section", { class: "metric-grid", "aria-label": "Estimate summary" }, metrics.map(([label, value]) =>
      h("div", { class: "metric" }, p(label), h("strong", null, value)))),
    card("Withholding reconciliation", ledger([
      ["Total withheld", lkr(result.withheld)],
      ["Liability minus withholding", lkr(result.difference)],
      [result.status, lkr(result.reconciliation_amount), true],
    ])),
  ];
}

function breakdown(result) {
  return card("Calculation breakdown",
    ledger([
      ["Employment plus bank interest", lkr(result.ordinary_income)],
      ["Personal relief applied (up to " + lkr(result.personal_relief) + ")", lkr(result.relief_applied)],
      ["Ordinary income after relief", lkr(result.taxable_ordinary)],
    ]),
    table(["Band", "Taxed in band", "Rate", "Tax"], result.slabs.map((row, index) => [
      row.width === null ? "Balance" : (index === 0 ? "First " : "Next ") + lkr(row.width),
      lkr(row.taxable), row.rate + "%", lkr(row.tax),
    ]), "Ordinary income tax slabs"),
    ledger([
      ["Ordinary income tax", lkr(result.ordinary_tax)],
      ["Freelance tax at " + result.freelance_rate + "%", lkr(result.freelance_tax)],
      ["Total tax liability", lkr(result.liability)],
    ]));
}

function askSection(result) {
  const question = h("textarea", {
    name: "question", maxlength: QUESTION_LIMIT, rows: "3", required: "",
    placeholder: "Why is there a balance payable?", autocomplete: "off", spellcheck: "false",
  });
  const answer = h("p", { class: "answer", role: "status", hidden: "" });
  const form = h("form", { class: "form-stack", autocomplete: "off" },
    field("Question about this estimate", question),
    h("small", null, "Up to 500 characters. The question stays on this page."),
    button("Get an explanation", "submit", "primary"));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!question.value.trim()) return;
    showLine(answer, explain(result, question.value));
  });
  return card("Ask a question", form, answer);
}

function resultsPage({ id, label, result }) {
  return [
    heading(label, "Year of assessment " + result.year + " · Annual income " + lkr(result.total_income),
      link("Printable report", "#/report/" + id, "button secondary")),
    ...summary(result), breakdown(result),
    h("section", { class: "card explanation" }, h("h2", null, "Plain-language explanation"), p(explain(result))),
    askSection(result),
  ];
}

function reportPage({ id, label, result }) {
  const print = button("Print or save PDF", "button", "primary");
  print.addEventListener("click", () => window.print());
  return [
    heading("Tax estimate report", label + " · TaxWise LK · Year of assessment " + result.year,
      h("div", { class: "form-actions no-print" }, link("Back to results", "#/results/" + id), print)),
    card("Annual inputs", table(["Source", "Income", "Tax withheld"], [
      ...SOURCES.map(([income, withheld, source]) => [source, lkr(result.inputs[income]), lkr(result.inputs[withheld])]),
      ["Total", lkr(result.total_income), lkr(result.withheld)],
    ], "Annual income and withholding")),
    breakdown(result), ...summary(result),
  ];
}

function comparisonResults({ year, scenarios }) {
  const rows = [
    ["Tax liability", "liability"],
    ["Effective rate", "effective_rate"],
    ["Estimated take-home", "take_home"],
    ["Ordinary income tax", "ordinary_tax"],
    ["Freelance tax", "freelance_tax"],
    ["Reconciliation", "status"],
  ].map(([label, key]) => [label, ...scenarios.map(({ result }) =>
    key === "effective_rate" ? result[key] + "%" :
      key === "status" ? result.status + " · " + lkr(result.reconciliation_amount) : lkr(result[key]))]);
  const names = scenarios.map(({ label }, index) => h("span", null,
    label, label === "Scenario " + (index + 1) ? null : h("small", { class: "scenario-number" }, "Scenario " + (index + 1))));
  const generic = scenarios.map(({ result }, index) => ({ label: "Scenario " + (index + 1), result }));
  return [
    card("Scenario estimates", p("Year of assessment " + year, "muted"), table(["Annual estimate", ...names], rows, "Comparison")),
    h("section", { class: "card explanation" }, h("h2", null, "What drives the differences"),
      p(explain({ scenarios: generic }))),
  ];
}

function comparePage() {
  const saved = store.comparison();
  const fields = Array.from({ length: 3 }, (_, index) => {
    const previous = saved?.scenarios[index];
    const label = input("label", { maxlength: "80", placeholder: ["Current", "Plus freelance", "After a raise"][index] });
    label.value = previous?.label ?? "";
    return h("fieldset", { class: "scenario" },
      h("legend", null, "Scenario " + (index + 1) + (index ? " (optional)" : "")),
      field("Label (optional)", label), amountFields(previous?.amounts));
  });
  const error = errorLine();
  const form = h("form", { class: "form-stack" },
    h("div", { class: "year-select" }, yearField(saved?.year)),
    h("div", { class: "scenario-grid" }, fields), error,
    button("Compare estimates", "submit", "primary"));
  const output = h("div", { class: "page comparison-output", tabindex: "-1" }, saved ? comparisonResults(saved) : []);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    try {
      const scenarios = fields.map((item) => ({ label: item.querySelector('[name="label"]').value, amounts: readAmounts(item) }));
      const comparison = comparisonModel(scenarios, form.elements.year.value);
      store.saveComparison(comparison);
      showLine(error, "");
      output.replaceChildren(...comparisonResults(comparison));
      output.focus();
    } catch (errorInfo) {
      showLine(error, errorInfo.message);
    }
  });
  return [
    heading("Compare scenarios", "Enter up to three sets of annual LKR amounts. Leave unused scenarios blank."),
    output, card("Scenario inputs", form),
  ];
}

function aboutPage() {
  return [
    heading("About and limitations", "A browser-only demonstration of Sri Lankan personal income tax estimation."),
    card("Browser storage", p("There is no application server and there are no accounts. This browser stores assessments and the latest comparison without encryption. Anyone using this browser can see the shared demo data. Use Delete all my data to clear it.")),
    card("Server features", p("Logins, separate users, an admin role, encrypted identifier storage, server-side audit logging, and real AI calls are unavailable here. The Flask app provides those features. Run app.py from the repository root using the Flask setup in the README.")),
    card("Tax assumptions", p("This demo uses the repository’s 2025/26 rule set. It combines employment and bank interest for ordinary income, applies personal relief to ordinary income, and models foreign-currency freelance services at a flat 15%. Verify service-export eligibility and withholding credits with the IRD.")),
  ];
}

function missing(title, message) {
  return [heading(title, message), card("Assessment", link("Go to Assessment", "#/assessment", "button secondary"))];
}

function render({ focus = true } = {}) {
  const hash = location.hash === "#main" ? "#/assessment" : location.hash || "#/assessment";
  const match = /^#\/([a-z-]+)(?:\/([a-f0-9]+))?$/.exec(hash);
  const [, page, id] = match ?? [];
  let content;
  if (page === "results" || page === "report") {
    const saved = store.assessments();
    const assessment = id ? saved.find((item) => item.id === id) : saved[0];
    content = assessment ? (page === "results" ? resultsPage(assessment) : reportPage(assessment)) :
      missing(page === "results" ? "Assessment results" : "Tax estimate report",
        id ? "That assessment is unavailable in this browser." : "Calculate an assessment to see this page.");
  } else {
    const pages = { assessment: assessmentPage, compare: comparePage, about: aboutPage };
    content = !id && Object.hasOwn(pages, page) ? pages[page]() : missing("Page unavailable", "Choose a page from the navigation.");
  }
  for (const item of nav) {
    if (item.getAttribute("href") === "#/" + page) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  outlet.replaceChildren(...content);
  document.querySelector("title").textContent = outlet.querySelector("h1").textContent + " · TaxWise LK";
  if (focus) main.focus();
}

document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  main.focus();
});
document.querySelector("#delete-data").addEventListener("click", () => {
  if (!window.confirm("Delete all locally saved assessments and scenarios for this demo?")) return;
  try {
    store.clear();
    history.replaceState(null, "", "#/assessment");
    render();
    showLine(notice, "Local demo data deleted.");
  } catch (error) {
    showLine(notice, error.message);
  }
});
window.addEventListener("hashchange", () => {
  showLine(notice, "");
  render();
});
window.addEventListener("storage", (event) => {
  if (store.isDeletedKey(event)) render({ focus: false });
});
render({ focus: false });

if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("./sw.js").catch(() => {
    // The current page remains usable if the browser cannot cache the app.
  });
}

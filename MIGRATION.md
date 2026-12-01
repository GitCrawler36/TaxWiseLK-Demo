# TaxWise LK Flask-to-static migration

The baseline is the tracked Flask project at commit `7001f6c`. This inventory covers its Python sources, rule data, templates, stylesheet, tests, and setup files. The existing Flask implementation stays in place. GitHub Pages serves only `docs/`.

## Modules and supporting files

| Flask file | Static equivalent or disposition |
| --- | --- |
| `app.py` | `docs/app.js` provides the shell, hash routing, forms, and actions. `docs/index.html` is the entry point. |
| `taxengine.py` | `docs/engine.js` preserves the result shape and formulas using integer hundredths of a rupee and half-up rounding. |
| `rules/2025_26.json` | `docs/rules.js` contains the same 2025/26 values, keyed by year. |
| `security.py` | `docs/security.js` ports normalization, redaction, the question limit, and matching identifiers in numeric results. Account field validation is dropped because the preview collects no profile. |
| `ai.py` | `docs/explanations.js` ports the deterministic text and topic matching. The payload builder remains a tested utility. Provider transport, model configuration, and response validation are dropped because no request is sent. |
| `database.py` | `docs/storage.js` uses namespaced browser storage for assessments and the latest comparison. SQLite, database relations, and account creation are dropped. |
| `seed.py` | Account and database seeding is dropped. Assessment offers a fictional example using the original “Salary and savings” figures. |
| `static/style.css` | `docs/style.css` carries the green visual style, responsive layout, and print rules. |
| `tests/conftest.py` | Dropped. Static Node tests import pure modules directly and need no Flask client, temporary SQLite database, or Fernet key. |
| `requirements.txt`, `pytest.ini` | Kept for Flask. Static tests use `package.json` and Node’s built-in runner. The browser uses no dependencies. |
| `.env.example`, `.gitignore` | Kept for Flask. The static app reads no environment config or server keys. |
| `README.md`, `DEMO_WALKTHROUGH.txt` | README gains static instructions and assumptions. The existing text walkthrough stays specific to Flask. |

## Routes and templates

| Flask route | Static equivalent or disposition |
| --- | --- |
| `GET /` | Empty hash or `#/assessment`. The form and saved assessments share the landing page. |
| `GET/POST /register` | Dropped. No account is created. |
| `GET/POST /login` | Dropped. The assessment opens directly. |
| `POST /logout` | Dropped. There is no session. |
| `GET/POST /assessments/new` | `#/assessment`. A local form handler calculates and saves an assessment. |
| `GET /assessments/<id>` | `#/results/<id>`; `#/results` opens the latest assessment or an empty state. |
| `POST /assessments/<id>/ask` | Inline results form answers locally. Questions and answers are not persisted. |
| `GET /assessments/<id>/report` | `#/report/<id>`; `#/report` opens the latest report or an empty state. |
| `GET/POST /compare` | `#/compare`. The same engine calculates up to three scenarios. The latest comparison is saved locally. |
| `GET /security` | Dropped from the final static demo. |
| `GET /audit` | Endpoint and audit roles are dropped. |
| Flask error handlers and static route | Unknown hash and missing assessment states render locally. The static host serves assets directly. |
| New static route | `#/about` documents limitations and where to find the Flask implementation. |

| Jinja template | Static equivalent or disposition |
| --- | --- |
| `base.html` | `docs/index.html` shell, navigation, footer and route outlet. |
| `home.html` | Saved-assessment list on the Assessment page. |
| `new.html` | Assessment form and validation. |
| `result.html` | Results, breakdown, deterministic explanation, question form. |
| `compare.html` | Scenario forms and comparison table. |
| `report.html` | Printable report of original inputs and calculated results. |
| `security.html` | Dropped from the final static demo. |
| `audit.html` | Dropped. There is no static audit view. |
| `auth.html` | Dropped. The static app has no accounts. |
| `error.html` | Route and missing-data states in `app.js`. |
| `_csrf.html` | Dropped. There are no authenticated POSTs or sessions. |
| `_form.html` | Shared year and income form builders in `app.js`. |
| `_notice.html` | Persistent fictional-data and tax advice notice in `index.html`. |
| `_summary.html` | Shared metric and reconciliation components in `app.js`. |
| `_breakdown.html` | Shared slab table and relief ledger in `app.js`. |

## Persistence and server-only features

Browser keys are scoped by deployment path and schema version, with no user namespace.

| SQLite table or new data | Static equivalent or disposition |
| --- | --- |
| `users` | Dropped. No login, identity, ownership, roles, or profile. |
| `assessments` | `taxwise-static:v1:<path>:assessments`. Stores local IDs, labels and calculation snapshots. |
| `audit_log` | Dropped. Delete all my data also clears the retired local activity key. |
| `ai_trace` | Dropped. The static UI has no payload inspector. |
| Comparison, previously temporary | `taxwise-static:v1:<path>:comparison` stores the latest scenario set and result snapshots. |

| Dropped server or account feature | Static behavior |
| --- | --- |
| Login and registration | Open straight to assessment. |
| Password hashing | No password or passphrase input. |
| Sessions | Navigation and local data work without authenticated state or cookies. |
| Lockout | No authentication attempts exist. |
| CSRF | No account cookies, server mutations, or POSTs. Forms run locally. |
| User separation | Anyone using the same deployment in the same browser can see its local data. |
| Admin role | The same features are available to everyone. |
| Encrypted NIC/TIN storage | The static demo collects no identifiers. |
| Server-side audit log | The final static demo records no activity log. |
| Real AI API calls | Explanations are deterministic. A real integration would use a server to keep credentials out of the browser. |

Flask’s response headers do not carry over to GitHub Pages. The static HTML uses a CSP meta tag with same-origin assets, no inline scripts and no outbound connections. HTTP-only directives such as `frame-ancestors` are outside that meta policy’s scope. Dynamic DOM text is inserted with `textContent`.

## Existing tax rules

The only year is `2025/26`. Personal relief is LKR **1,800,000**, capped at employment plus bank interest. The ordinary taxable amount runs through these bands in order:

| Taxable band width (LKR) | Rate |
| --- | --- |
| First 1,000,000 | 6% |
| Next 500,000 | 18% |
| Next 500,000 | 24% |
| Next 500,000 | 30% |
| Remaining balance | 36% |

Foreign-currency freelance income is taxed independently at **15%** with no personal relief. Round each slab’s tax and freelance tax before summing. Round combined APIT, AIT and freelance withholding once. A positive liability-minus-withholding difference is **Balance payable**, a negative difference is **Refund due**, and zero is **Settled**. The reconciliation amount is the absolute difference. Take-home is total income less the rounded liability, rounded to whole rupees. Effective rate is liability as a percentage of total income, rounded to two decimals, or zero at zero income. The Python engine accepts nonnegative finite amounts with a maximum of LKR **999,999,999,999.99** and precision of at most two significant decimal places. Its rounding is `ROUND_HALF_UP`. Income, relief and slab bases can retain cents in the output.

## Existing engine tests and Node mapping

Each row maps to the same assertion or parameterized cases in `tests/engine.test.js`.

| Python test | Existing inputs and expected result |
| --- | --- |
| `test_employment_liability` | Employment **1,800,000 → 0**, **2,400,000 → 36,000**, **3,000,000 → 96,000**, **5,000,000 → 672,000** liability. |
| `test_employment_interest_withholding` | Employment **2,400,000**, APIT **30,000**, interest **300,000**, AIT **15,000** → liability **54,000**, withheld **45,000**, **Balance payable**, signed and absolute difference **9,000**. |
| `test_employment_and_freelance` | Employment **2,400,000**, freelance **1,000,000**, APIT **36,000** → liability **186,000**, **Balance payable**, difference **150,000**, effective rate **5.47%**, take-home **3,214,000**. |
| `test_refund_due` | Employment **2,400,000**, APIT **50,000** → **Refund due**, difference **−14,000**, reconciliation amount **14,000**. |
| `test_rejects_invalid_amounts` | Employment values **`"-0.01"`**, **`-1`**, **`"NaN"`**, **`"Infinity"`**, **`"1.001"`**, and **`"broken"`** each raise an error. |
| `test_scenarios_match_individual_calculations` | Compare employment **2,400,000**, employment **2,400,000** plus freelance **1,000,000**, and employment **3,000,000** for 2025/26. Each full result equals a separate calculation. |
| `test_comparison_range` | **0** and **4** scenarios each raise an error. |
| `test_only_ordinary_income_receives_relief` | Employment **50,000**, freelance **`"10.00"`**, freelance withholding **`"1.50"`** → relief **50,000**, freelance tax and withholding both **2**, **Settled**, difference **0**. |
| `test_slab_rows_add_up_and_zero_effective_rate` | Employment **5,000,000** → slab tax amounts **[60,000, 90,000, 120,000, 150,000, 252,000]** sum to ordinary tax. Empty inputs produce **0%** effective rate. |
| `test_unsupported_year` | **`../2025_26`** raises an unsupported-year error. |

## Existing security tests and disposition

| Python test | Static equivalent or disposition |
| --- | --- |
| `test_redaction` | `tests/security.test.js` covers the exact ten cases, including old and new NICs and local and international phone formats. |
| `test_outbound_payload_and_trace` | `tests/security.test.js` checks that the preview drops sample identifiers, retains placeholders, and escapes forged closing tags. Provider delivery and encrypted trace persistence are dropped. |
| `test_identifier_entered_as_amount_stays_offline` | `tests/security.test.js` checks that a matching identifier amount is masked. All previews are already offline. |
| `test_other_users_and_admin_are_isolated` | Dropped. No users, account ownership, or admin views. |
| `test_missing_or_invalid_csrf_is_rejected` | Dropped. No server POSTs or CSRF tokens. |
| `test_password_and_profile_identifiers_at_rest` | Dropped. No passwords, profiles, or encrypted database fields. |
| `test_lockout_and_cookie_headers` | Dropped. No login, sessions, cookies, or lockout. |
| `test_headers_on_success_error_redirect_and_css` | `tests/security.test.js` checks the HTML policy and text-only rendering. Flask HTTP headers are outside the static app. |
| `test_provider_failure_uses_offline_template` | The provider-failure branch is dropped. `tests/security.test.js` covers the deterministic template directly. |
| `test_provider_cannot_add_a_new_numeric_result` | Dropped. There is no provider response. |
| `test_demo_walkthrough` | Browser smoke check for assessment, results, comparison, report, About, and deletion. Login and logout steps are dropped. |

Static checks cover the 500-character cap in the payload utility, results from the comparison model, and deletion behavior, including cleanup of the retired activity key.

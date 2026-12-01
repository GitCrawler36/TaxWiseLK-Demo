# TaxWise LK

TaxWise LK is a university cybersecurity demo for estimating Sri Lankan personal income tax. It calculates annual liability and reconciles it with tax withheld, compares up to three scenarios, produces a printable report, and explains the figures in plain language. **Estimate only, not tax advice. Use fictional data only.**

## Static browser demo

The static edition is in `docs/`. It opens directly on Assessment and uses plain HTML, CSS, and JavaScript modules. No build or dependency installation is needed. The original Flask edition is still available under the setup instructions below. See [MIGRATION.md](MIGRATION.md) for the port inventory and the original engine test cases.

### Run locally

From the repository root:

```sh
cd docs
python -m http.server 8000 --bind 127.0.0.1
```

Open [the static demo at 127.0.0.1:8000](http://127.0.0.1:8000/). Use `python3` if that is the Python command on your system. As an alternative, run `npx serve docs` from the repository root and open the URL it prints. ES modules need an HTTP origin, so opening `index.html` directly via `file://` is unsupported.

Select **Load example** on Assessment, then **Calculate estimate**. The example yields LKR **54,000** liability, **45,000** withheld, and **9,000** balance payable. Ask a question about the result, open **Report** and select **Print or save PDF**, or use **Compare** for up to three alternatives.

### Tests

From the repository root with Node.js 20 or later:

```sh
node --test
# or
npm test
```

### Publish on GitHub Pages

1. Push the changes to the branch you want to publish, for example `main`.
2. Open the repository’s **Settings → Pages**. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
3. Select the branch, choose **/docs** as the folder, then click **Save**. Open the URL shown in Pages after deployment.

GitHub Pages availability for private repositories depends on the GitHub plan. [GitHub Pages publishing source documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

### Static assumptions and limitations

- The static app uses the same 2025/26 rules and rounding points as Flask. It stores exact cents for calculations and rounds the same outputs to whole rupees. The tax assumptions below apply to both editions.
- This is shared, unencrypted browser storage for fictional data. It holds calculated assessment snapshots and the latest scenario set for this deployment path. **Delete all my data** clears those records. There is no cross-device sync. Questions stay on the current page.
- There is no application server, account, session, admin role, encrypted identifier storage, audit log, or AI API call. A real AI integration would keep credentials on a server.
- The app makes no external requests. Supported browsers cache the local assets on HTTPS or localhost after the first successful load, so the app can also reopen offline. A browser that blocks caching can still use the open page offline. Bump the cache version in `docs/sw.js` when releasing changes to cached files.

## Flask setup on Windows PowerShell

Open PowerShell in the folder containing `app.py`. In the original workspace, this is the `taxwise` folder. Use Python 3.11 or later:

```powershell
python -m venv .venv
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe app.py
```

Open [TaxWise LK at localhost:5000](http://localhost:5000). The seed script is optional. It creates two sample assessments under `demo@example.com` and a separate audit administrator, `admin@example.com`. It prints both random passwords once and preserves existing accounts on a repeat run. On a Windows machine where the Store alias takes precedence, use a working Python 3.11+ executable or `py -3.11 -m venv .venv` to create the environment.

In a second PowerShell window, run the tests from the same folder:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

On macOS or Linux, start in the folder containing `app.py`:

```sh
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
python -m pip install -r requirements.txt
python seed.py
python app.py
# In a second terminal with the environment activated:
python -m pytest -q
```

## Flask demo walkthrough

1. Register using a fictional full name such as **Demo Applicant** and an `example.com` address. Use a new demo password with at least 12 characters. Optional fake NIC and TIN values are `000000000V` and `000000000`. Sign in.
2. Create a **New assessment** for **2025/26**. Enter LKR **2,400,000** in employment income, **300,000** in interest, **30,000** APIT withheld, and **15,000** AIT withheld. The result shows a liability of **54,000**, withholding of **45,000**, and a balance payable of **9,000**.
3. Under **Ask a question**, enter `Why is there a balance payable?` The offline answer explains how the liability and withholding produce the balance.
4. Under **Compare**, use **2,400,000** employment as the first scenario. Add **1,000,000** freelance income to a second scenario with the same employment income. The estimated liabilities are **36,000** and **186,000**. Add a third scenario with **3,000,000** employment for an estimated liability of **96,000**.
5. Open **Printable report** from the saved assessment and use your browser’s Print menu to print it or save it as PDF.
6. Open **Audit log** to see events for your account. Sign out and use the seeded administrator to view the system-wide audit log. Audit entries contain a UTC timestamp, numeric account ID when known, action, and object ID when applicable.

## Tax assumptions to verify

| Area | Demo calculation |
| --- | --- |
| Assessment year | 2025/26, from 1 April 2025 through 31 March 2026. Inputs are annual amounts in LKR. |
| Ordinary income | Employment and bank interest are added together. Up to LKR 1,800,000 in personal relief offsets this amount. |
| Progressive bands | The first LKR 1,000,000 of ordinary taxable income is taxed at 6%. The next LKR 500,000 bands are taxed at 18%, 24% and 30% respectively. Any remaining amount is taxed at 36%. |
| Freelance services | The full LKR equivalent of entered foreign-currency freelance income is taxed at a flat 15%. Personal relief applies only to ordinary income. |
| Withholding | APIT, bank interest AIT and freelance withholding are accepted as entered and treated as credits against this year’s total liability. A negative difference is labelled “Refund due” for the demo. Confirm credit eligibility and the refund process with the IRD. |
| Effective rate and take-home | Liability divided by total income, expressed as a percentage. The rate is zero when total income is zero. Take-home is total income less liability and represents income tax only. |
| Precision | Amounts accept up to two decimal places, up to LKR 999,999,999,999.99 per field. The engine uses Decimal and rounds each tax component, total withholding, and take-home to the nearest rupee, with ties rounded up. The effective rate is shown to up to two decimal places. |

The IRD’s 2025/26 chart lists the relief and progressive bands above and describes **15% as a maximum rate** for qualifying service exports. The notice specifies services used outside Sri Lanka, paid in foreign currency, and remitted through a bank to Sri Lanka. Verify eligibility, taxable gains or profits, relief allocation, the treatment of bank interest, creditable withholding and currency conversion before using any figures outside the demo. [IRD 2025/26 tax chart](https://www.ird.gov.lk/en/publications/SitePages/Tax_Chart_2526.aspx?menuid=140407) · [IRD notice PN/IT/2025-01](https://www.ird.gov.lk/en/Lists/Latest%20News%20%20Notices/Attachments/666/PN_IT_2025-01_26032025_E.pdf)

The engine discovers year files under `rules/`. Add a `YYYY_YY.json` file following [the 2025/26 rules](rules/2025_26.json) for another year that uses the same calculation structure. Each saved assessment retains the engine result generated at creation. Comparisons are displayed immediately and are temporary.

## Configuration and security

| Environment variable | Purpose |
| --- | --- |
| `AI_PROVIDER` | `none` (default), `openai`, or `anthropic`. Offline mode uses local result-based templates. |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | Optional API keys, supplied only through the environment or a local ignored `.env`. |
| `OPENAI_MODEL`, `ANTHROPIC_MODEL` | Optional model overrides. The sample values are in `.env.example`. |
| `TAXWISE_SECRET_KEY`, `TAXWISE_FERNET_KEY` | Flask session signing secret and the URL-safe base64 Fernet key. On first startup, missing values generate separate keys in the ignored `instance/` directory and log a warning. Retain the Fernet key for as long as you retain its database. |
| `TAXWISE_DATABASE` | Optional SQLite path. The default is `instance/taxwise.sqlite3`. |
| `TAXWISE_COOKIE_SECURE` | Defaults to `0` for localhost HTTP. Set to `1` if serving through HTTPS. |

Registration always creates a user role. An administrator can see audit metadata. Passwords use Werkzeug scrypt, and five failed sign-ins to the same normalized email trigger a ten-minute, in-memory lockout. Sessions use HttpOnly and SameSite=Lax cookies and rotate the CSRF token on sign-in. Every POST requires that token. Security headers apply to pages, redirects, errors and static responses.

Fernet encrypts NIC, TIN and the retained original AI question. SQLite also stores the fictional account names, labels and assessment values. Keep the database and key files local. The Security page shows the last prepared explanation request and its delivery status. A provider receives engine figures and generic scenario labels, plus the redacted question, if present. The pattern-based redaction covers the profile full name, supported NIC and TIN formats, Sri Lankan phone numbers and email addresses. If an amount matches a numeric profile identifier, the trace masks it and the explanation stays offline. A provider response with a new numeric value falls back to the local explanation. All calculation figures shown in the UI and report come from the engine.

## Out of scope

Business income outside the simplified foreign-service scenario, capital gains, rental income, other reliefs, MFA, file uploads, real IRD integration, and the proposed 2027/28 rules. This project is intended for a local classroom demonstration.

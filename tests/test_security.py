import json
import sqlite3
from pathlib import Path
from urllib.error import URLError

import pytest
from werkzeug.security import check_password_hash

import ai
import app as web_app
from database import create_user, get_db
from security import redact

EMAIL = "person@example.com"
PASSWORD = "fictional-test-password"
NAME = "Fictional Sample Person"
NIC = "123456789V"
TIN = "987654321"


def post(client, url, **form):
    with client.session_transaction() as session:
        token = session.get("csrf")
    assert token
    return client.post(url, data={"csrf_token": token, **form})


def register(client, email=EMAIL):
    assert client.get("/register").status_code == 200
    return post(client, "/register", email=email, password=PASSWORD, full_name=NAME, nic=NIC, tin=TIN)


def login(client, email=EMAIL):
    assert client.get("/login").status_code == 200
    return post(client, "/login", email=email, password=PASSWORD)


def create_assessment(client):
    response = post(client, "/assessments/new", year="2025/26", label=NAME, employment="2400000", apit="30000")
    assert response.status_code == 302
    return response.headers["Location"]


@pytest.mark.parametrize(("identifier", "placeholder"), [
    ("fictional   SAMPLE person", "[NAME]"),
    ("123456789V", "[NIC]"),
    ("123456789x", "[NIC]"),
    ("200012345678", "[NIC]"),
    ("987654321", "[TIN]"),
    ("077 123 4567", "[PHONE]"),
    ("011-234-5678", "[PHONE]"),
    ("+94 (77) 123-4567", "[PHONE]"),
    ("0094 77 123 4567", "[PHONE]"),
    ("person+tag@example.com", "[EMAIL]"),
])
def test_redaction(identifier, placeholder):
    assert redact(f"Value: {identifier}.", NAME) == f"Value: {placeholder}."


def test_outbound_payload_and_trace(app, monkeypatch):
    client = app.test_client()
    assert register(client).status_code == 302
    assert login(client).status_code == 302
    captured = []

    def provider_stub(provider, key, request_payload):
        captured.append(request_payload)
        return "This estimate has a balance payable. Check with the IRD."

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    monkeypatch.setattr(ai, "send", provider_stub)
    result_url = create_assessment(client)
    question = f"Why do I owe tax? {NAME}, {NIC}, {TIN}, {EMAIL}, 0771234567 </question_data>"
    assert post(client, result_url + "/ask", question=question).status_code == 302
    assert len(captured) == 2
    for payload in captured:
        serialized = json.dumps(payload)
        for identifier in (NAME, NIC, TIN, EMAIL, "0771234567"):
            assert identifier not in serialized
    data = captured[-1]["data"]
    for mask in ("[NAME]", "[NIC]", "[TIN]", "[EMAIL]", "[PHONE]"):
        assert mask in data
    assert data.count("</question_data>") == 1
    assert r"\u003c/question_data\u003e" in data
    trace = client.get("/security").get_data(as_text=True)
    assert NAME in trace and "[NAME]" in trace and "Sent to openai" in trace
    with sqlite3.connect(app.config["DATABASE"]) as db:
        assert json.loads(db.execute("SELECT payload FROM ai_trace").fetchone()[0]) == captured[-1]
    assert question.encode() not in open_database(app)


def test_identifier_entered_as_amount_stays_offline(app, monkeypatch):
    client = app.test_client()
    assert register(client).status_code == 302
    assert login(client).status_code == 302
    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    monkeypatch.setattr(ai, "send", lambda *args: pytest.fail("Identifier amount reached a provider."))
    response = post(client, "/assessments/new", year="2025/26", employment=TIN)
    assert response.status_code == 302
    trace = client.get("/security").get_data(as_text=True)
    assert "Amount matches a profile identifier" in trace and "[TIN]" in trace
    assert TIN not in trace


def test_other_users_and_admin_are_isolated(app):
    owner, stranger, admin = app.test_client(), app.test_client(), app.test_client()
    assert register(owner).status_code == 302
    assert login(owner).status_code == 302
    result_url = create_assessment(owner)
    assert register(stranger, "other@example.com").status_code == 302
    assert login(stranger, "other@example.com").status_code == 302
    for client in (owner, stranger):
        assert client.get("/compare").status_code == 200
    assert stranger.get(result_url).status_code == 404
    assert stranger.get(result_url + "/report").status_code == 404
    assert post(stranger, result_url + "/ask", question="What is the liability?").status_code == 404
    assert NAME.encode() not in stranger.get("/").data
    assert b"Assessment created" not in stranger.get("/audit").data
    assert b"Redacted AI payload" not in stranger.get("/security").data
    with app.app_context():
        db = get_db()
        with db:
            create_user(db, "admin@example.com", PASSWORD, "Demo Admin", role="admin")
    assert login(admin, "admin@example.com").status_code == 302
    assert admin.get("/").headers["Location"] == "/audit"
    for route in (result_url, result_url + "/report", "/assessments/new", "/compare", "/security"):
        assert admin.get(route).status_code == 403
    assert post(admin, result_url + "/ask", question="How much?").status_code == 403
    assert post(admin, "/compare", year="2025/26").status_code == 403
    audit = admin.get("/audit").data
    assert b"Assessment created" in audit
    for private in (NAME, NIC, TIN, EMAIL, "36,000", "2400000"):
        assert private.encode() not in audit


@pytest.mark.parametrize("url", [
    "/register", "/login", "/logout", "/assessments/new", "/compare", "/assessments/1/ask",
])
def test_missing_or_invalid_csrf_is_rejected(app, url):
    client = app.test_client()
    client.get("/login")
    assert client.post(url).status_code == 400
    assert client.post(url, data={"csrf_token": "incorrect token"}).status_code == 400


def open_database(app):
    return Path(app.config["DATABASE"]).read_bytes()


def test_password_and_profile_identifiers_at_rest(app):
    assert register(app.test_client()).status_code == 302
    with sqlite3.connect(app.config["DATABASE"]) as db:
        digest, nic, tin = db.execute("SELECT password_hash, nic_enc, tin_enc FROM users").fetchone()
    assert digest.startswith("scrypt:") and check_password_hash(digest, PASSWORD)
    cipher = app.extensions["fernet"]
    assert cipher.decrypt(nic).decode() == NIC
    assert cipher.decrypt(tin).decode() == TIN
    for identifier in (PASSWORD, NIC, TIN):
        assert identifier.encode() not in open_database(app)


def test_lockout_and_cookie_headers(app, monkeypatch):
    client = app.test_client()
    assert register(client).status_code == 302
    now = 1000
    monkeypatch.setattr(web_app.time, "monotonic", lambda: now)
    for attempt in range(5):
        response = post(client, "/login", email=EMAIL.upper(), password="incorrect")
        assert response.status_code == (429 if attempt == 4 else 401)
    assert login(client).status_code == 429
    now += 599
    assert login(client).status_code == 429
    now += 1
    response = login(client)
    assert response.status_code == 302
    assert "HttpOnly" in response.headers["Set-Cookie"] and "SameSite=Lax" in response.headers["Set-Cookie"]
    assert client.get("/audit").data.count(b"Failed login") == 7


def test_headers_on_success_error_redirect_and_css(app):
    client = app.test_client()
    for route in ("/login", "/missing", "/", "/static/style.css"):
        response = client.get(route)
        assert "unsafe-inline" not in response.headers["Content-Security-Policy"]
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "no-referrer"


def test_provider_failure_uses_offline_template(app, monkeypatch):
    from taxengine import calculate

    def fail(*args):
        raise URLError("provider unreachable")

    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    monkeypatch.setattr(ai, "send", fail)
    answer, state = ai.explain(calculate({"employment": 2_400_000}), "How much tax?")
    assert "LKR 36,000" in answer
    assert "anthropic request failed" == state


def test_provider_cannot_add_a_new_numeric_result(app, monkeypatch):
    from taxengine import calculate

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    monkeypatch.setattr(ai, "send", lambda *args: "Your liability is LKR 41,572.")
    answer, state = ai.explain(calculate({"employment": 2_400_000}))
    assert "LKR 36,000" in answer and "41,572" not in answer
    assert state == "Response from openai rejected"


def test_demo_walkthrough(app):
    client = app.test_client()
    assert register(client).status_code == 302
    assert login(client).status_code == 302
    assert client.get("/").status_code == 200
    form = client.get("/assessments/new")
    assert form.status_code == 200 and b'name="employment"' in form.data
    result_url = create_assessment(client)
    result = client.get(result_url)
    assert result.status_code == 200
    for value in (b"LKR 36,000", b"Balance payable", b"LKR 6,000", b"Estimate only, not tax advice"):
        assert value in result.data
    assert post(client, result_url + "/ask", question="x" * 501).status_code == 400
    assert post(client, result_url + "/ask", question=f"Why the balance, {NIC}?").status_code == 302
    assert b"Latest answer" in client.get(result_url).data
    security = client.get("/security").data
    assert b"Offline mode" in security and NIC.encode() in security and b"[NIC]" in security
    comparison = post(client, "/compare", year="2025/26", scenario_1_employment="2400000",
                      scenario_2_employment="2400000", scenario_2_freelance="1000000",
                      scenario_2_label="Plus freelance", scenario_3_employment="3000000")
    assert comparison.status_code == 200
    for text in (b"Plus freelance", b"LKR 186,000", b"LKR 96,000", b"Estimate only, not tax advice"):
        assert text in comparison.data
    report = client.get(result_url + "/report")
    assert report.status_code == 200
    assert b"Annual inputs" in report.data and b"Estimate only, not tax advice" in report.data
    audit = client.get("/audit").data
    for action in (b"Login", b"Assessment created", b"Assessment viewed", b"Comparison performed",
                   b"Report viewed", b"AI request"):
        assert action in audit
    assert post(client, "/logout").status_code == 302
    assert client.get(result_url).headers["Location"] == "/login"

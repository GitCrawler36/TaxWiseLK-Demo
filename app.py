"""TaxWise LK Flask application and local entry point."""

import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from functools import wraps
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from flask import (
    Flask, abort, current_app, flash, g, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import ai
import taxengine
from database import audit, create_user, get_db, initialize
from security import EMAIL, NIC_FIELD, QUESTION_LIMIT, TIN_FIELD, mask_identifier_amounts, redact

BASE = Path(__file__).resolve().parent
CAP = 5
LOCK_SECONDS = 600


def local_secret(app, setting, filename, generate):
    explicit = app.config.get(setting)
    if explicit:
        return explicit
    path = Path(app.instance_path) / filename
    # Publish the complete key atomically, even if two processes start together.
    temp_path = path.with_name(f".{filename}.{secrets.token_hex(8)}")
    if not path.exists():
        descriptor = os.open(temp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(descriptor, "w", encoding="ascii") as handle:
                handle.write(generate() + "\n")
            try:
                os.link(temp_path, path)
            except FileExistsError:
                pass
            else:
                app.logger.warning("%s missing; generated a local demo key in %s", setting, path)
        finally:
            temp_path.unlink(missing_ok=True)
    return path.read_text(encoding="ascii").strip()


def create_app(test_config=None):
    load_dotenv(BASE / ".env")
    config = dict(test_config or {})
    instance = config.pop("INSTANCE_PATH", BASE / "instance")
    app = Flask(__name__, instance_path=str(Path(instance).resolve()))
    app.config.from_mapping(
        SECRET_KEY=os.getenv("TAXWISE_SECRET_KEY"),
        TAXWISE_FERNET_KEY=os.getenv("TAXWISE_FERNET_KEY"),
        DATABASE=os.getenv("TAXWISE_DATABASE") or str(Path(app.instance_path) / "taxwise.sqlite3"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("TAXWISE_COOKIE_SECURE") == "1",
        TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"],
        MAX_CONTENT_LENGTH=16 * 1024,
        MAX_FORM_MEMORY_SIZE=16 * 1024,
    )
    app.config.update(config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.secret_key = local_secret(app, "SECRET_KEY", "session.key", lambda: secrets.token_hex(32))
    app.extensions["fernet"] = Fernet(
        local_secret(app, "TAXWISE_FERNET_KEY", "fernet.key", lambda: Fernet.generate_key().decode())
    )
    app.extensions["attempts"] = {}
    app.extensions["login_lock"] = threading.Lock()
    app.extensions["dummy_hash"] = generate_password_hash(secrets.token_urlsafe(), method="scrypt")
    initialize(app)
    app.add_template_filter(ai.lkr, "lkr")
    app.jinja_env.globals.update(
        sources=taxengine.SOURCES, fields=taxengine.FIELDS, assessment_years=taxengine.years,
        question_limit=QUESTION_LIMIT,
    )
    app.before_request(prepare_request)
    app.after_request(security_headers)
    for status in (400, 403, 404, 405, 413, 429, 500):
        app.register_error_handler(status, error_page)
    app.add_url_rule("/", view_func=home)
    app.add_url_rule("/register", view_func=register, methods=["GET", "POST"])
    app.add_url_rule("/login", view_func=login, methods=["GET", "POST"])
    app.add_url_rule("/logout", view_func=logout, methods=["POST"])
    app.add_url_rule("/assessments/new", view_func=new_assessment, methods=["GET", "POST"])
    app.add_url_rule("/assessments/<int:assessment_id>", view_func=assessment)
    app.add_url_rule("/assessments/<int:assessment_id>/ask", view_func=ask, methods=["POST"])
    app.add_url_rule("/assessments/<int:assessment_id>/report", view_func=report)
    app.add_url_rule("/compare", view_func=comparison, methods=["GET", "POST"])
    app.add_url_rule("/security", view_func=security_page)
    app.add_url_rule("/audit", view_func=audit_page)
    return app


def prepare_request():
    if request.method == "POST":
        expected = session.get("csrf", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
            abort(400, "The security token is missing or expired. Return to the form and try again.")
    if request.endpoint == "static":
        return
    g.user = None
    user_id = session.get("user_id")
    if user_id:
        g.user = get_db().execute(
            "SELECT id, role, full_name FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)


def security_headers(response):
    response.headers.update({
        "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; "
                                   "script-src 'self'; form-action 'self'; base-uri 'none'; "
                                   "frame-ancestors 'none'",
        "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    })
    return response


def error_page(error):
    return render_template("error.html", error=error), error.code


def signed_in(view=None, *, financial=False):
    def decorate(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            if not g.user:
                return redirect(url_for("login"))
            if financial and g.user["role"] != "user":
                abort(403)
            return handler(*args, **kwargs)
        return wrapped
    return decorate(view) if view else decorate


@signed_in
def home():
    if g.user["role"] == "admin":
        return redirect(url_for("audit_page"))
    entries = get_db().execute(
        """SELECT id, label, created_at FROM assessments
           WHERE user_id = ? ORDER BY id DESC""", (g.user["id"],)
    ).fetchall()
    return render_template("home.html", entries=entries)


def register():
    if g.user:
        return redirect(url_for("home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().casefold()
        name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        nic = request.form.get("nic", "").strip().upper()
        tin = request.form.get("tin", "").strip()
        error = None
        if len(email) > 254 or not EMAIL.fullmatch(email) or any(char.isspace() for char in email):
            error = "Enter a valid demo email address."
        elif not 1 <= len(name) <= 100:
            error = "Enter a demo name of up to 100 characters."
        elif not 12 <= len(password) <= 128:
            error = "Use a password between 12 and 128 characters."
        elif nic and not NIC_FIELD.fullmatch(nic):
            error = "Use nine digits followed by V or X, or twelve digits for the NIC."
        elif tin and not TIN_FIELD.fullmatch(tin):
            error = "Use nine digits for the TIN."
        if error:
            return render_template("auth.html", registering=True, error=error), 400
        db = get_db()
        try:
            with db:
                create_user(db, email, password, name, nic, tin)
        except sqlite3.IntegrityError:
            return render_template("auth.html", registering=True, error="This email is already registered."), 400
        flash("Demo account created. Sign in to continue.")
        return redirect(url_for("login"))
    return render_template("auth.html", registering=True)


def login():
    if g.user:
        return redirect(url_for("home"))
    if request.method == "GET":
        return render_template("auth.html", registering=False)
    email = request.form.get("email", "").strip().casefold()
    password = request.form.get("password", "")
    if len(email) > 254:
        email = ""
    db = get_db()
    attempts = current_app.extensions["attempts"]
    with current_app.extensions["login_lock"]:
        now = time.monotonic()
        for account, (_, deadline) in list(attempts.items()):
            if deadline <= now:
                del attempts[account]
        failures, _ = attempts.get(email, (0, 0))
        user = db.execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
        user_id = user["id"] if user else None
        stored_hash = user["password_hash"] if user else current_app.extensions["dummy_hash"]
        valid = failures < CAP and len(password) <= 128 and check_password_hash(stored_hash, password)
        if user and valid:
            attempts.pop(email, None)
            with db:
                audit(db, "Login", user_id)
            session.clear()
            session["user_id"] = user_id
            session["csrf"] = secrets.token_urlsafe(32)
            return redirect(url_for("home"))
        if failures < CAP:
            failures += 1
            attempts[email] = (failures, now + LOCK_SECONDS)
        with db:
            audit(db, "Failed login", user_id)
    if failures >= CAP:
        return render_template("auth.html", error="Too many failed attempts. Try again after 10 minutes."), 429
    return render_template("auth.html", error="Email or password is incorrect."), 401


@signed_in
def logout():
    session.clear()
    return redirect(url_for("login"))


def owned_assessment(assessment_id):
    row = get_db().execute(
        "SELECT * FROM assessments WHERE id = ? AND user_id = ?", (assessment_id, g.user["id"])
    ).fetchone()
    if row is None:
        abort(404)
    return row


def explain_for_user(result, question=None, object_id=None):
    clean_question = redact(question, g.user["full_name"]) if question else None
    cipher = current_app.extensions["fernet"]
    original = cipher.encrypt(question.encode()) if question else None
    db = get_db()
    profile = db.execute("SELECT nic_enc, tin_enc FROM users WHERE id = ?", (g.user["id"],)).fetchone()
    identifiers = {}
    for field, mask in (("nic_enc", "[NIC]"), ("tin_enc", "[TIN]")):
        if profile[field]:
            identifier = cipher.decrypt(profile[field]).decode()
            if identifier.isdecimal():
                identifiers[identifier] = mask
    safe_result = mask_identifier_amounts(result, identifiers) if identifiers else result
    outbound = ai.payload(safe_result, clean_question)
    with db:
        event = audit(db, "AI request", g.user["id"], object_id)
        db.execute(
            """INSERT INTO ai_trace (user_id, audit_id, original_enc, payload, delivery)
               VALUES (?, ?, ?, ?, 'Prepared')
               ON CONFLICT(user_id) DO UPDATE SET audit_id = excluded.audit_id,
                   original_enc = excluded.original_enc, payload = excluded.payload,
                   delivery = excluded.delivery""",
            (g.user["id"], event, original, json.dumps(outbound)),
        )
    if safe_result != result:
        answer = ai.offline_explanation(result, clean_question)
        delivery = "Offline mode · Amount matches a profile identifier"
    else:
        answer, delivery = ai.explain(result, clean_question)
    with db:
        db.execute("UPDATE ai_trace SET delivery = ? WHERE audit_id = ?", (delivery, event))
    return answer


def form_inputs(prefix=""):
    return {key: request.form.get(prefix + key, "").strip() or "0" for key in taxengine.FIELDS}


@signed_in(financial=True)
def new_assessment():
    if request.method == "GET":
        return render_template("new.html")
    label = request.form.get("label", "").strip() or "Annual assessment"
    year = request.form.get("year", "")
    try:
        if len(label) > 80:
            raise ValueError("Use a label of up to 80 characters.")
        result = taxengine.calculate(form_inputs(), year)
    except ValueError as error:
        return render_template("new.html", error=str(error)), 400
    db = get_db()
    with db:
        assessment_id = db.execute(
            "INSERT INTO assessments (user_id, label, result) VALUES (?, ?, ?)",
            (g.user["id"], label, json.dumps(result)),
        ).lastrowid
        audit(db, "Assessment created", g.user["id"], assessment_id)
    explanation = explain_for_user(result, object_id=assessment_id)
    with db:
        db.execute("UPDATE assessments SET explanation = ? WHERE id = ?", (explanation, assessment_id))
    return redirect(url_for("assessment", assessment_id=assessment_id))


@signed_in(financial=True)
def assessment(assessment_id):
    row = owned_assessment(assessment_id)
    db = get_db()
    with db:
        audit(db, "Assessment viewed", g.user["id"], assessment_id)
    result = json.loads(row["result"])
    explanation = row["explanation"] or ai.offline_explanation(result, None)
    return render_template("result.html", row=row, result=result, explanation=explanation)


@signed_in(financial=True)
def ask(assessment_id):
    row = owned_assessment(assessment_id)
    question = request.form.get("question", "")
    if not question.strip() or len(question) > QUESTION_LIMIT:
        abort(400, f"Enter a question between 1 and {QUESTION_LIMIT} characters.")
    answer = explain_for_user(json.loads(row["result"]), question, assessment_id)
    db = get_db()
    with db:
        db.execute("UPDATE assessments SET answer = ? WHERE id = ?", (answer, assessment_id))
    return redirect(url_for("assessment", assessment_id=assessment_id) + "#ask")


@signed_in(financial=True)
def report(assessment_id):
    row = owned_assessment(assessment_id)
    db = get_db()
    with db:
        audit(db, "Report viewed", g.user["id"], assessment_id)
    return render_template("report.html", row=row, result=json.loads(row["result"]))


@signed_in(financial=True)
def comparison():
    if request.method == "GET":
        return render_template("compare.html")
    labels = []
    scenarios = []
    year = request.form.get("year", "")
    try:
        for index in range(1, 4):
            prefix = f"scenario_{index}_"
            label = request.form.get(prefix + "label", "").strip()
            if index > 1 and not label and not any(
                request.form.get(prefix + key, "").strip() for key in taxengine.FIELDS
            ):
                continue
            if len(label) > 80:
                raise ValueError("Use scenario labels of up to 80 characters.")
            labels.append(label or f"Scenario {len(labels) + 1}")
            scenarios.append(form_inputs(prefix))
        results = taxengine.compare(scenarios, year)
    except ValueError as error:
        return render_template("compare.html", error=str(error)), 400
    db = get_db()
    with db:
        audit(db, "Comparison performed", g.user["id"])
    ai_result = {"scenarios": [
        {"label": f"Scenario {index}", "result": result}
        for index, result in enumerate(results, start=1)
    ]}
    explanation = explain_for_user(ai_result)
    return render_template(
        "compare.html", results=list(zip(labels, results)), explanation=explanation, year=year
    )


@signed_in(financial=True)
def security_page():
    trace = get_db().execute("SELECT * FROM ai_trace WHERE user_id = ?", (g.user["id"],)).fetchone()
    original = ""
    messages = None
    if trace:
        if trace["original_enc"]:
            original = current_app.extensions["fernet"].decrypt(trace["original_enc"]).decode()
        messages = json.loads(trace["payload"])
    return render_template("security.html", trace=trace, original=original, messages=messages)


@signed_in
def audit_page():
    statement = "SELECT timestamp, user_id, action, object_id FROM audit_log"
    is_admin = g.user["role"] == "admin"
    params = () if is_admin else (g.user["id"],)
    if not is_admin:
        statement += " WHERE user_id = ?"
    entries = get_db().execute(statement + " ORDER BY id DESC", params).fetchall()
    return render_template("audit.html", entries=entries, is_admin=is_admin)


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)

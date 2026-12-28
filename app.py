"""A team appreciation board for an internal portal."""
import os
import secrets
import sqlite3
from time import time
from datetime import datetime, timezone
from pathlib import Path

import click
from flask import (Flask, abort, current_app, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash


def db():
    if "connection" not in g:
        g.connection = sqlite3.connect(current_app.config["DATABASE"])
        g.connection.row_factory = sqlite3.Row
        g.connection.execute("PRAGMA foreign_keys = ON")
    return g.connection


def initialize(password):
    database = db()
    database.executescript(Path(__file__).with_name("schema.sql").read_text())
    if database.execute("SELECT 1 FROM users").fetchone():
        raise click.ClickException("Accounts already exist. Use a fresh demo database.")
    with database:
        for handle, name, role in [
            ("sky", "Sky Finch", "employee"),
            ("fern", "Fern Rowe", "employee"),
            ("wren", "Wren Moss", "admin"),
        ]:
            database.execute(
                "INSERT INTO users(username,name,password_hash,role) VALUES (?,?,?,?)",
                (handle, name, generate_password_hash(password), role),
            )


def number(value):
    if not value or not value.isascii() or not value.isdecimal() or len(value) > 19:
        abort(400, "Choose a valid identifier.")
    if not 0 < int(value) < 2**63:
        abort(400, "Choose a valid identifier.")
    return int(value)


def field(name, limit):
    value = request.form.get(name, "").strip()
    if not value or len(value) > limit or "\0" in value:
        abort(400, f"Enter a {name} between 1 and {limit} characters.")
    return value


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("KUDOS_SECRET"),
        DATABASE=os.path.join(app.instance_path, "kudos.sqlite"),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("KUDOS_HTTPS") == "1",
        MAX_CONTENT_LENGTH=32_768,
    )
    app.config.update(config or {})
    if not app.secret_key:
        raise RuntimeError("Set KUDOS_SECRET before starting the app.")
    Path(app.config["DATABASE"]).parent.mkdir(exist_ok=True, parents=True)

    @app.cli.command("init-demo")
    @click.password_option()
    def init_demo(password):
        """Create three fictional accounts with a shared local demo password."""
        if len(password) < 12:
            raise click.ClickException("Choose at least 12 characters.")
        initialize(password)
        click.echo("Ready. Sign in as sky, fern or wren (administrator).")

    @app.teardown_appcontext
    def close_db(_error):
        connection = g.pop("connection", None)
        if connection is not None:
            connection.close()

    @app.template_filter("when")
    def when(stamp):
        return datetime.fromtimestamp(stamp, timezone.utc).strftime("%d %b %Y · %H:%M UTC")

    @app.before_request
    def protect():
        if request.endpoint == "static":
            return
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe()
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if not token.isascii() or not secrets.compare_digest(token, session["csrf"]):
                abort(403, "Refresh the page before submitting again.")
        g.user = None
        if "uid" in session:
            g.user = db().execute("SELECT id,name,role FROM users WHERE id=?",
                                  (session["uid"],)).fetchone()
        if request.endpoint != "login" and not g.user:
            return redirect(url_for("login"), code=303)
        if request.endpoint in {"moderation", "moderate"} and g.user["role"] != "admin":
            abort(403, "Only administrators can moderate messages.")

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.errorhandler(sqlite3.Error)
    def unavailable(error):
        app.logger.error("Storage failure at %s (%s)", request.endpoint, type(error).__name__)
        return render_template("error.html", detail="Storage unavailable. Try again soon."), 503

    def problem(error):
        app.logger.warning("Request rejected at %s (%s)", request.endpoint, error.code)
        return render_template("error.html", detail=error.description), error.code

    for code in (400, 401, 403, 404, 409, 413, 429, 500):
        app.register_error_handler(code, problem)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html")
        user = db().execute("SELECT * FROM users WHERE username=?",
                            (request.form.get("username", "").strip().lower(),)).fetchone()
        if not user or not check_password_hash(user["password_hash"], request.form.get("password", "")):
            abort(401, "Check your username and password and try again.")
        session.clear()
        session.update(uid=user["id"], csrf=secrets.token_urlsafe())
        return redirect(url_for("home"), code=303)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"), code=303)

    def board(review):
        cursor = number(request.args["before"]) if "before" in request.args else None
        rows = db().execute("""
            SELECT k.*, s.name AS sender, r.name AS recipient
            FROM kudos k JOIN users s ON k.sender_id=s.id JOIN users r ON k.recipient_id=r.id
            WHERE (? OR k.is_visible) AND (? IS NULL OR k.id < ?)
            ORDER BY k.id DESC LIMIT 11""", (review, cursor, cursor)).fetchall()
        people = db().execute("SELECT id,name FROM users WHERE id<>? ORDER BY name",
                              (g.user["id"],)).fetchall()
        return render_template("board.html", review=review, people=people,
                               posts=rows[:10], older=rows[9]["id"] if len(rows) > 10 else None)

    @app.get("/")
    def home():
        return board(False)

    @app.get("/moderation")
    def moderation():
        return board(True)

    @app.post("/kudos")
    def send():
        sender = g.user["id"]
        recipient = number(request.form.get("recipient_id"))
        message = field("message", 500)
        normalized = " ".join(message.casefold().split())
        with db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = int(time())
            if sender == recipient or not connection.execute(
                "SELECT 1 FROM users WHERE id=?", (recipient,)
            ).fetchone():
                abort(400, "Choose a colleague from the list.")
            recent = connection.execute(
                "SELECT recipient_id,normalized FROM kudos WHERE sender_id=? AND created_at>?",
                (sender, now - 60),
            ).fetchall()
            if any(r["recipient_id"] == recipient and r["normalized"] == normalized for r in recent):
                abort(409, "This message was sent already. Give it a minute.")
            if len(recent) >= 5:
                abort(429, "Five posts sent. Please wait a minute.")
            connection.execute("""
                INSERT INTO kudos(sender_id,recipient_id,message,normalized,created_at)
                VALUES (?,?,?,?,?)""", (sender, recipient, message, normalized, now))
        return redirect(url_for("home"), code=303)

    @app.post("/moderation/<post_id>")
    def moderate(post_id):
        post_id = number(post_id)
        reason, action = field("reason", 200), request.form.get("action")
        if action not in ("hide", "restore", "delete"):
            abort(400, "Choose a moderation action.")
        if action == "delete" and request.form.get("confirm") != "yes":
            abort(400, "Confirm deletion before trying again.")
        with db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT is_visible FROM kudos WHERE id=?", (post_id,)).fetchone()
            if not row:
                abort(404)
            actor, now = g.user["id"], int(time())
            if action == "delete":
                connection.execute("DELETE FROM kudos WHERE id=?", (post_id,))
            else:
                visible = action == "restore"
                if row["is_visible"] == visible:
                    abort(409, "Another administrator already applied this change.")
                connection.execute("""
                    UPDATE kudos SET is_visible=?, moderated_by=?, moderated_at=?,
                    reason_for_moderation=? WHERE id=?""", (visible, actor, now, reason, post_id))
            connection.execute("""
                INSERT INTO moderation(kudos_id,actor_id,action,reason,created_at)
                VALUES (?,?,?,?,?)""", (post_id, actor, action, reason, now))
        return redirect(url_for("moderation"), code=303)

    return app

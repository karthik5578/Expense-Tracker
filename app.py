import os
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
import secrets

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(16)
app.config["DATABASE"] = os.path.join(app.root_path, "expenses.db")
CATEGORIES = ["Food", "Transport", "Housing", "Bills", "Shopping", "Health", "Fun", "Other"]


def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("""CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY,
            spent_on TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            cents INTEGER NOT NULL CHECK (cents > 0))""")
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


@app.before_request
def csrf_protect():
    if request.method == "POST":
        token = session.get("csrf")
        if not token or request.form.get("csrf") != token:
            abort(400)


@app.context_processor
def helpers():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"csrf": session["csrf"], "money": lambda c: f"{c / 100:,.2f}"}


@app.get("/")
def index():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    args = (month + "%",)
    rows = db().execute(
        "SELECT * FROM expenses WHERE spent_on LIKE ? ORDER BY spent_on DESC, id DESC", args
    ).fetchall()
    totals = db().execute(
        "SELECT category, SUM(cents) AS cents FROM expenses WHERE spent_on LIKE ? "
        "GROUP BY category ORDER BY cents DESC", args
    ).fetchall()
    return render_template(
        "index.html", rows=rows, totals=totals, month=month,
        total=sum(r["cents"] for r in rows),
        categories=CATEGORIES, today=date.today().isoformat(),
    )


@app.post("/add")
def add():
    form = request.form
    try:
        spent_on = date.fromisoformat(form["spent_on"]).isoformat()
        amount = Decimal(form["amount"])
        if not amount.is_finite() or not 0 < amount <= 1_000_000_000:
            raise ValueError
        cents = int(round(amount * 100))
        description = form["description"].strip()
        category = form["category"]
        if not cents or not description or category not in CATEGORIES:
            raise ValueError
    except (KeyError, ValueError, InvalidOperation):
        flash("Enter a date, a description and an amount above zero.")
        return redirect(url_for("index"))
    with db() as conn:
        conn.execute(
            "INSERT INTO expenses (spent_on, description, category, cents) VALUES (?, ?, ?, ?)",
            (spent_on, description, category, cents),
        )
    return redirect(url_for("index", month=spent_on[:7]))


@app.post("/delete/<int:expense_id>")
def delete(expense_id):
    with db() as conn:
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    return redirect(url_for("index", month=request.form.get("month")))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")

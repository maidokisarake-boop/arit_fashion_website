from flask import Flask, render_template, request, redirect, url_for, flash, session
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
import secrets
from pathlib import Path
from datetime import date

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "arit_fashion.db"

app = Flask(__name__)
app.secret_key = os.environ.get("ARIT_SECRET_KEY", "change-this-secret-key-before-deployment")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("ARIT_HTTPS", "").lower() in {"1", "true", "yes"},
)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_no TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        phone TEXT,
        email TEXT,
        address TEXT,
        programme TEXT NOT NULL,
        date_registered TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Active'
    );
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        attendance_date TEXT NOT NULL,
        status TEXT NOT NULL,
        UNIQUE(student_id, attendance_date),
        FOREIGN KEY(student_id) REFERENCES students(id)
    );
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        payment_type TEXT NOT NULL,
        amount REAL NOT NULL,
        payment_date TEXT NOT NULL,
        note TEXT,
        FOREIGN KEY(student_id) REFERENCES students(id)
    );
    """)
    admin = conn.execute("SELECT id FROM users WHERE username = ?", ("admin",)).fetchone()
    if not admin:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ("admin", generate_password_hash("Arit@12345"))
        )
    conn.commit()
    conn.close()

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

@app.before_request
def csrf_protection():
    if request.method == "POST":
        token = session.get("csrf_token")
        supplied = request.form.get("csrf_token")
        if not token or not supplied or not secrets.compare_digest(token, supplied):
            flash("Your session expired or the form was invalid. Please try again.", "danger")
            if "user_id" in session:
                return redirect(request.referrer or url_for("dashboard"))
            return redirect(url_for("login"))

@app.context_processor
def inject_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return {"csrf_token": session["csrf_token"]}

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = db()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    conn = db()
    total = conn.execute("SELECT COUNT(*) n FROM students").fetchone()["n"]
    active = conn.execute("SELECT COUNT(*) n FROM students WHERE status='Active'").fetchone()["n"]
    today = date.today().isoformat()
    present = conn.execute("SELECT COUNT(*) n FROM attendance WHERE attendance_date=? AND status='Present'", (today,)).fetchone()["n"]
    revenue = conn.execute("SELECT COALESCE(SUM(amount),0) total FROM payments").fetchone()["total"]
    recent = conn.execute("""
        SELECT s.student_no, s.full_name, s.programme, s.date_registered
        FROM students s ORDER BY s.id DESC LIMIT 5
    """).fetchall()
    conn.close()
    return render_template("dashboard.html", total=total, active=active, present=present,
                           revenue=revenue, recent=recent, today=today)

@app.route("/students")
@login_required
def students():
    q = request.args.get("q", "").strip()
    conn = db()
    if q:
        rows = conn.execute("""
            SELECT * FROM students
            WHERE student_no LIKE ? OR full_name LIKE ? OR phone LIKE ?
               OR email LIKE ? OR programme LIKE ?
            ORDER BY id DESC
        """, (f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
    else:
        rows = conn.execute("SELECT * FROM students ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("students.html", students=rows, q=q)

@app.route("/students/new", methods=["GET", "POST"])
@login_required
def new_student():
    if request.method == "POST":
        data = {k: request.form.get(k, "").strip() for k in
                ["student_no", "full_name", "phone", "email", "address", "programme"]}
        if not data["student_no"] or not data["full_name"] or not data["programme"]:
            flash("Student ID, full name and programme are required.", "danger")
            return render_template("student_form.html", student=data)
        conn = db()
        try:
            conn.execute("""
                INSERT INTO students (student_no, full_name, phone, email, address, programme, date_registered)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (data["student_no"], data["full_name"], data["phone"], data["email"],
                  data["address"], data["programme"], date.today().isoformat()))
            conn.commit()
            flash("Student registered successfully.", "success")
            return redirect(url_for("students"))
        except sqlite3.IntegrityError:
            flash("That Student ID is already in use. Please enter a unique ID.", "danger")
        finally:
            conn.close()
    return render_template("student_form.html", student={})

@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    conn = db()
    student = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
    if not student:
        conn.close()
        flash("Student not found.", "danger")
        return redirect(url_for("students"))
    if request.method == "POST":
        data = [request.form.get(k, "").strip() for k in
                ["student_no", "full_name", "phone", "email", "address", "programme", "status"]]
        attempted = dict(zip(
            ["student_no", "full_name", "phone", "email", "address", "programme", "status"],
            data
        ))
        if not data[0] or not data[1] or not data[5]:
            flash("Student ID, full name and programme are required.", "danger")
            student = dict(student)
            student.update(attempted)
            conn.close()
            return render_template("student_form.html", student=student, editing=True)
        try:
            conn.execute("""
                UPDATE students SET student_no=?, full_name=?, phone=?, email=?, address=?, programme=?, status=?
                WHERE id=?
            """, (*data, student_id))
            conn.commit()
            flash("Student record updated.", "success")
            conn.close()
            return redirect(url_for("students"))
        except sqlite3.IntegrityError:
            flash("Student ID must be unique.", "danger")
            student = dict(student)
            student.update(attempted)
    conn.close()
    return render_template("student_form.html", student=student, editing=True)

@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    conn = db()
    selected_date = request.values.get("attendance_date", date.today().isoformat())
    try:
        selected_date = date.fromisoformat(selected_date).isoformat()
    except (TypeError, ValueError):
        selected_date = date.today().isoformat()
    if request.method == "POST":
        for key, value in request.form.items():
            if key.startswith("status_"):
                try:
                    sid = int(key.split("_", 1)[1])
                except (TypeError, ValueError):
                    continue
                if value not in {"Present", "Absent", "Late"}:
                    continue
                conn.execute("""
                    INSERT INTO attendance (student_id, attendance_date, status)
                    VALUES (?, ?, ?)
                    ON CONFLICT(student_id, attendance_date) DO UPDATE SET status=excluded.status
                """, (sid, selected_date, value))
        conn.commit()
        flash("Attendance saved.", "success")
    rows = conn.execute("""
        SELECT s.id, s.student_no, s.full_name, s.programme, a.status
        FROM students s LEFT JOIN attendance a
        ON s.id=a.student_id AND a.attendance_date=?
        WHERE s.status='Active' ORDER BY s.full_name
    """, (selected_date,)).fetchall()
    conn.close()
    return render_template("attendance.html", students=rows, selected_date=selected_date)

@app.route("/payments", methods=["GET", "POST"])
@login_required
def payments():
    conn = db()
    if request.method == "POST":
        try:
            sid = int(request.form.get("student_id", ""))
            amount = float(request.form.get("amount", "0"))
            kind = request.form.get("payment_type", "").strip()
            pdate = request.form.get("payment_date") or date.today().isoformat()
            pdate = date.fromisoformat(pdate).isoformat()
            note = request.form.get("note", "").strip()
            exists = conn.execute("SELECT id FROM students WHERE id=?", (sid,)).fetchone()
            if not exists or amount <= 0 or not kind:
                raise ValueError()
            conn.execute("INSERT INTO payments (student_id,payment_type,amount,payment_date,note) VALUES (?,?,?,?,?)",
                         (sid, kind, amount, pdate, note))
            conn.commit()
            flash("Payment recorded successfully.", "success")
        except (ValueError, TypeError):
            flash("Please provide a valid student, payment type and amount.", "danger")
    student_list = conn.execute("SELECT id, student_no, full_name FROM students ORDER BY full_name").fetchall()
    rows = conn.execute("""
        SELECT p.*, s.student_no, s.full_name FROM payments p
        JOIN students s ON s.id=p.student_id ORDER BY p.id DESC
    """).fetchall()
    total = conn.execute("SELECT COALESCE(SUM(amount),0) total FROM payments").fetchone()["total"]
    conn.close()
    return render_template("payments.html", students=student_list, payments=rows, total=total,
                           today=date.today().isoformat())

@app.route("/reports")
@login_required
def reports():
    conn = db()
    programme = conn.execute("""
        SELECT programme, COUNT(*) total FROM students GROUP BY programme ORDER BY programme
    """).fetchall()
    payment_types = conn.execute("""
        SELECT payment_type, SUM(amount) total FROM payments GROUP BY payment_type ORDER BY payment_type
    """).fetchall()
    conn.close()
    return render_template("reports.html", programme=programme, payment_types=payment_types)

@app.route("/settings")
@login_required
def settings():
    return render_template("settings.html")

@app.route("/settings/password", methods=["POST"])
@login_required
def change_password():
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if len(new_password) < 8:
        flash("New password must be at least 8 characters.", "danger")
        return redirect(url_for("settings"))
    if new_password != confirm_password:
        flash("New password and confirmation do not match.", "danger")
        return redirect(url_for("settings"))

    conn = db()
    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], current_password):
        conn.close()
        flash("Current password is incorrect.", "danger")
        return redirect(url_for("settings"))

    conn.execute(
        "UPDATE users SET password_hash=? WHERE id=?",
        (generate_password_hash(new_password), session["user_id"])
    )
    conn.commit()
    conn.close()
    flash("Password changed successfully.", "success")
    return redirect(url_for("settings"))

init_db()

if __name__ == "__main__":
    app.run(debug=True)

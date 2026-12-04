"""College Event Management System - Flask + SQLite, with login and roles.
Run:  pip install flask   then   python app.py   ->  http://localhost:5000
Admin (the school): admin@mvn.edu / admin123      Students: <email> / student123
"""
import os
import re
import sqlite3
from functools import wraps
from flask import Flask, jsonify, request, send_from_directory, g, session
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "events.db")
app = Flask(__name__, static_folder=os.path.join(BASE, "static"))
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def load_secret():
    path = os.path.join(BASE, "secret.key")
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(os.urandom(32))
    with open(path, "rb") as f:
        return f.read()


app.secret_key = os.environ.get("SECRET_KEY") or load_secret()

SCHEMA = """
CREATE TABLE IF NOT EXISTS Students (
  student_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  department TEXT NOT NULL DEFAULT 'SOET',
  password_hash TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student','admin'))
);
CREATE TABLE IF NOT EXISTS Events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  description TEXT DEFAULT '',
  event_date TEXT NOT NULL,
  venue TEXT NOT NULL,
  capacity INTEGER NOT NULL CHECK (capacity > 0)
);
CREATE TABLE IF NOT EXISTS Registrations (
  registration_id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES Students(student_id),
  event_id INTEGER NOT NULL REFERENCES Events(event_id),
  registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (student_id, event_id)
);
CREATE TABLE IF NOT EXISTS Feedback (
  feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES Students(student_id),
  event_id INTEGER NOT NULL REFERENCES Events(event_id),
  rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (student_id, event_id)
);
CREATE TABLE IF NOT EXISTS Notifications (
  notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
  message TEXT NOT NULL,
  audience TEXT NOT NULL DEFAULT 'all',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

STUDENTS = ["Mutende Mulenga", "Triumph Mpuya", "David Oscar", "Kimberly Makanaka",
            "Sharon Nkala", "Tashinga Gwara", "Nigel Chapwanya", "Aaron Amini",
            "Hastings Blackson"]
EVENTS = [
    ("Tech Talk: Careers in Data", "Guest speakers on data and AI careers.", "2026-12-02", "Seminar Hall", 80),
    ("SOET Hackathon", "24-hour team coding challenge.", "2026-12-10", "Computer Lab 3", 40),
    ("Cultural Day", "Music, food and performances from every region.", "2026-12-18", "Main Auditorium", 200),
]
ADMIN_EMAIL = "admin@mvn.edu"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def add_column(con, table, col, ddl):  # lets an older events.db upgrade itself
    if col not in [r[1] for r in con.execute(f"PRAGMA table_info({table})")]:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db():
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    add_column(con, "Students", "password_hash", "TEXT NOT NULL DEFAULT ''")
    add_column(con, "Students", "role", "TEXT NOT NULL DEFAULT 'student'")
    add_column(con, "Notifications", "audience", "TEXT NOT NULL DEFAULT 'all'")
    if con.execute("SELECT COUNT(*) FROM Events").fetchone()[0] == 0 and \
            con.execute("SELECT COUNT(*) FROM Students").fetchone()[0] == 0:
        for n in STUDENTS:
            con.execute("INSERT INTO Students(name,email,department) VALUES (?,?,'SOET')",
                        (n, n.lower().replace(" ", ".") + "@student.mvn.edu"))
        con.executemany("INSERT INTO Events(title,description,event_date,venue,capacity) VALUES (?,?,?,?,?)", EVENTS)
        con.execute("INSERT INTO Notifications(message) VALUES ('Welcome! 3 events are open for registration.')")
    default_pw = generate_password_hash("student123")
    con.execute("UPDATE Students SET password_hash=? WHERE password_hash=''", (default_pw,))
    if not con.execute("SELECT 1 FROM Students WHERE email=?", (ADMIN_EMAIL,)).fetchone():
        con.execute("INSERT INTO Students(name,email,department,password_hash,role) VALUES (?,?,?,?,'admin')",
                    ("School Admin", ADMIN_EMAIL, "Administration",
                     generate_password_hash(os.environ.get("ADMIN_PASSWORD", "admin123"))))
    con.commit()
    con.close()


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def query(sql, args=()):
    return [dict(r) for r in db().execute(sql, args).fetchall()]


def fail(msg, code=400):
    return jsonify({"error": msg}), code


def need(role=None):
    """Require a logged-in user, optionally with a specific role."""
    def deco(f):
        @wraps(f)
        def wrapper(*a, **k):
            uid = session.get("uid")
            row = db().execute("SELECT student_id,name,email,department,role FROM Students WHERE student_id=?",
                               (uid,)).fetchone() if uid else None
            if not row:
                session.clear()
                return fail("Please log in first.", 401)
            if role and row["role"] != role:
                return fail("Only the school admin can do this." if role == "admin" else "Only students can do this.", 403)
            g.user = dict(row)
            return f(*a, **k)
        return wrapper
    return deco


@app.errorhandler(Exception)
def handle_error(e):
    if hasattr(e, "code") and isinstance(e.code, int):
        return fail(getattr(e, "description", "Error"), e.code)
    return fail("Something went wrong on the server. Please try again.", 500)


@app.route("/")
def home():
    return send_from_directory(app.static_folder, "index.html")


# ---------- auth ----------
@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    row = db().execute("SELECT * FROM Students WHERE lower(email)=?", (email,)).fetchone()
    if not row or not check_password_hash(row["password_hash"], str(d.get("password") or "")):
        return fail("Wrong email or password.", 401)
    session.clear()
    session["uid"] = row["student_id"]
    return jsonify({k: row[k] for k in ("student_id", "name", "email", "department", "role")})


@app.post("/api/signup")
def signup():
    d = request.get_json(silent=True) or {}
    name, email, pw = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower(), str(d.get("password") or "")
    if not name or not EMAIL_RE.match(email):
        return fail("Enter your name and a valid email.")
    if len(pw) < 6:
        return fail("Password must be at least 6 characters.")
    con = db()
    try:
        cur = con.execute("INSERT INTO Students(name,email,department,password_hash,role) VALUES (?,?,?,?,'student')",
                          (name, email, (d.get("department") or "SOET").strip() or "SOET", generate_password_hash(pw)))
    except sqlite3.IntegrityError:
        return fail("That email is already registered. Try logging in.", 409)
    con.commit()
    session.clear()
    session["uid"] = cur.lastrowid
    return jsonify({"student_id": cur.lastrowid, "name": name, "email": email, "department": "SOET", "role": "student"}), 201


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/me")
@need()
def me():
    return jsonify(g.user)


# ---------- data ----------
@app.get("/api/students")
@need("admin")
def students():
    return jsonify(query("SELECT student_id,name,email,department FROM Students WHERE role='student' ORDER BY name"))


@app.get("/api/events")
@need()
def events():
    return jsonify(query("""
        SELECT e.*, COUNT(r.registration_id) AS registered,
               (SELECT ROUND(AVG(rating),1) FROM Feedback f WHERE f.event_id = e.event_id) AS avg_rating
        FROM Events e LEFT JOIN Registrations r ON r.event_id = e.event_id
        GROUP BY e.event_id ORDER BY e.event_date"""))


@app.post("/api/events")
@need("admin")
def create_event():
    d = request.get_json(silent=True) or {}
    title, date, venue = (d.get("title") or "").strip(), (d.get("event_date") or "").strip(), (d.get("venue") or "").strip()
    try:
        cap = int(d.get("capacity"))
    except (TypeError, ValueError):
        return fail("Capacity must be a number.")
    if not title or not date or not venue or cap < 1:
        return fail("Title, date, venue and a capacity of at least 1 are required.")
    con = db()
    con.execute("INSERT INTO Events(title,description,event_date,venue,capacity) VALUES (?,?,?,?,?)",
                (title, (d.get("description") or "").strip(), date, venue, cap))
    con.execute("INSERT INTO Notifications(message) VALUES (?)", (f"New event: {title} on {date} at {venue}.",))
    con.commit()
    return jsonify({"ok": True}), 201


@app.post("/api/register")
@need("student")
def register():
    d = request.get_json(silent=True) or {}
    eid, con = d.get("event_id"), db()
    e = con.execute("SELECT title, capacity FROM Events WHERE event_id=?", (eid,)).fetchone()
    if not e:
        return fail("Event not found.", 404)
    if con.execute("SELECT COUNT(*) FROM Registrations WHERE event_id=?", (eid,)).fetchone()[0] >= e["capacity"]:
        return fail("This event is full.", 409)
    try:
        con.execute("INSERT INTO Registrations(student_id,event_id) VALUES (?,?)", (g.user["student_id"], eid))
    except sqlite3.IntegrityError:
        return fail("You are already registered for this event.", 409)
    con.execute("INSERT INTO Notifications(message,audience) VALUES (?, 'admin')",
                (f"{g.user['name']} registered for {e['title']}.",))
    con.commit()
    return jsonify({"ok": True}), 201


@app.get("/api/registrations")
@need()
def registrations():
    sql = """SELECT r.registration_id, r.event_id, s.name AS student, e.title AS event, e.event_date, r.registered_at
             FROM Registrations r JOIN Students s ON s.student_id=r.student_id
             JOIN Events e ON e.event_id=r.event_id"""
    if g.user["role"] == "admin":
        return jsonify(query(sql + " ORDER BY r.registered_at DESC"))
    return jsonify(query(sql + " WHERE r.student_id=? ORDER BY r.registered_at DESC", (g.user["student_id"],)))


@app.post("/api/feedback")
@need("student")
def add_feedback():
    d = request.get_json(silent=True) or {}
    eid = d.get("event_id")
    try:
        rating = int(d.get("rating"))
    except (TypeError, ValueError):
        return fail("Pick a rating from 1 to 5.")
    if not 1 <= rating <= 5:
        return fail("Pick a rating from 1 to 5.")
    con = db()
    if not con.execute("SELECT 1 FROM Registrations WHERE student_id=? AND event_id=?", (g.user["student_id"], eid)).fetchone():
        return fail("Register for the event before leaving feedback.", 403)
    try:
        con.execute("INSERT INTO Feedback(student_id,event_id,rating,comment) VALUES (?,?,?,?)",
                    (g.user["student_id"], eid, rating, (d.get("comment") or "").strip()))
    except sqlite3.IntegrityError:
        return fail("You already sent feedback for this event.", 409)
    con.commit()
    return jsonify({"ok": True}), 201


@app.get("/api/feedback")
@need()
def feedback():
    sql = """SELECT f.feedback_id, s.name AS student, e.title AS event, f.rating, f.comment, f.created_at
             FROM Feedback f JOIN Students s ON s.student_id=f.student_id
             JOIN Events e ON e.event_id=f.event_id"""
    if g.user["role"] == "admin":
        return jsonify(query(sql + " ORDER BY f.created_at DESC"))
    return jsonify(query(sql + " WHERE f.student_id=? ORDER BY f.created_at DESC", (g.user["student_id"],)))


@app.get("/api/notifications")
@need()
def notifications():
    where = "" if g.user["role"] == "admin" else "WHERE audience='all'"
    return jsonify(query(f"SELECT * FROM Notifications {where} ORDER BY notification_id DESC LIMIT 50"))


init_db()  # also runs on import, so hosts like PythonAnywhere work

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)

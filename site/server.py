#!/usr/bin/env python3
"""
Simple academic engagement and booking portal backend.

This script implements a lightweight HTTP server using only Python's
standard library.  It exposes a JSON‐based API for a handful of
resources (users, slots, bookings, rewards, redemptions) and serves
static files for the front‑end.  The intent of this backend is to
simulate the core behaviour of the Smart Academic Engagement and
Booking Portal described in the accompanying documentation.  It is
*not* a replacement for Django, but mirrors many of the concepts (URL
routing, JSON responses, role based logic) using built‑ins so that the
project remains self contained in an environment without access to
third‑party packages.

The API supports the following operations:

  • POST /api/login            – authenticate a user by username/password
  • GET  /api/slots            – list all bookable time slots
  • POST /api/slots            – create a new time slot (instructor only)
  • GET  /api/bookings         – list bookings for a user or instructor
  • POST /api/bookings         – book a slot (student only)
  • DELETE /api/bookings/<id>  – cancel an existing booking (student only)
  • POST /api/attendance       – mark a booking as attended or no‑show (instructor only)
  • GET  /api/rewards          – list available rewards
  • POST /api/redeem           – redeem a reward using points (student only)
  • POST /api/rewards          – create a new reward (admin only)

All JSON responses include at least a status and optional data field.
Static assets (HTML, JS, CSS) are served from the ``frontend/``
subdirectory.

To run the server locally execute::

    python3 server.py

This will listen on port 8000 by default.  You can override the
listening address using the ``HOST`` and ``PORT`` environment
variables.  For example, ``PORT=8080 python3 server.py`` will bind to
port 8080.

Note: the data is persisted to a ``data.json`` file in the same
directory as this script.  If you wish to reset the database simply
delete this file before restarting the server.
"""

from __future__ import annotations

import json
import os
import sys
import hashlib
import sqlite3
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Persistent storage configuration
#
# The Smart Academic Engagement Portal originally stored data in a JSON file
# located next to the server script (data.json) and used a SQLite database
# file (data.db) in the same directory for relational persistence.  When the
# entire project is distributed as a ZIP archive and extracted into a new
# directory for each run, those files are re‑created from the archive and any
# changes made during a previous session are lost.  To avoid data loss and
# allow information such as newly created users or audit logs to persist
# across runs, we now store the JSON/SQLite database files in a hidden
# directory under the user's home folder.  The directory name
# `.academic_portal_data` was chosen to minimise the likelihood of collisions
# with other files and to avoid cluttering the user's home directory.

import shutil  # used to copy default database into the persistent location

# Store all data in the project directory (same folder as server.py).
# This ensures that data.db is always updated in place and visible
# to any SQLite viewer opened on the project folder.
PERSIST_DIR = BASE_DIR

# Persistent JSON file – kept alongside data.db in the project folder.
DATA_FILE = os.path.join(PERSIST_DIR, 'data.json')


def load_data() -> dict:
    """Load persistent data from disk or create defaults if none exists.

    The data file stores persistent state for users, slots, bookings, rewards
    and newly introduced entities such as departments.  If the data file is
    corrupt or missing we fall back to a reasonable default seed.
    """
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as fp:
                return json.load(fp)
        except Exception:
            # fall back to defaults on parse error
            pass
    # default seed data with departments and extended user fields
    # Pre-computed SHA256 hashes for the default password "Pass@123".  All
    # default users are seeded with hashed passwords.  New instructors
    # created later will receive a default password of "P@ssw0rd" and will
    # be forced to change it on first login via the "needs_password_change"
    # flag.
    pass_hash = hashlib.sha256("Pass@123".encode("utf-8")).hexdigest()
    return {
        "next_ids": {
            "user": 5,
            "slot": 3,
            "booking": 1,
            "reward": 7,
            "redemption": 1,
            "department": 3,
            # Next id for notifications
            "notification": 1,
            # Next id for courses (used for course management)
            "course": 1
        },
        # Departments list for organising instructors and filtering
        "departments": [
            {"id": 1, "name": "Computer Science"},
            {"id": 2, "name": "Engineering"}
        ],
        # Prepopulated users with hashed passwords.  For production, always
        # store hashed passwords and never plain text.  Each user has
        # additional profile fields (full_name, student_id and email).  Each
        # user may also have a "needs_password_change" flag indicating
        # whether they must update their password after first login.
        "users": [
            {
                "id": 1,
                "username": "student1",
                "password": pass_hash,
                "role": "student",
                "points": 1200,
                "no_shows": 0,
                "suspended_until": None,
                "transactions": [],
                "department_id": 1,
                "absences": {},
                "needs_password_change": False,
                # Extended profile fields
                "full_name": "Student One",
                "student_id": "S1001",
                "email": "student1@example.com",
                "agreed_terms": True
            },
            {
                "id": 2,
                "username": "student2",
                "password": pass_hash,
                "role": "student",
                "points": 300,
                "no_shows": 2,
                "suspended_until": None,
                "transactions": [],
                "department_id": 2,
                "absences": {},
                "needs_password_change": False,
                "full_name": "Student Two",
                "student_id": "S1002",
                "email": "student2@example.com",
                "agreed_terms": True
            },
            {
                "id": 3,
                "username": "instructor1",
                "password": pass_hash,
                "role": "instructor",
                "points": 0,
                "no_shows": 0,
                "suspended_until": None,
                "transactions": [],
                "department_id": 1,
                "no_show_limit": 3,
                "needs_password_change": False,
                "full_name": "Instructor One",
                "student_id": None,
                "email": "instructor1@example.com",
                "agreed_terms": True
            },
            {
                "id": 4,
                "username": "admin1",
                "password": pass_hash,
                "role": "admin",
                "points": 0,
                "no_shows": 0,
                "suspended_until": None,
                "transactions": [],
                "department_id": None,
                "needs_password_change": False,
                "full_name": "Admin User",
                "student_id": None,
                "email": "admin1@example.com",
                "agreed_terms": True
            }
        ],
        # Preseeded slots for demonstration
        "slots": [
            {
                "id": 1,
                "instructor_id": 3,
                "date": "2026-02-21",
                "start_time": "10:00",
                "end_time": "10:30",
                "capacity": 2,
                "type": "Office Hours",
                "bookings": []
            },
            {
                "id": 2,
                "instructor_id": 3,
                "date": "2026-02-22",
                "start_time": "14:00",
                "end_time": "14:30",
                "capacity": 1,
                "type": "Office Hours",
                "bookings": []
            }
        ],
        "bookings": [],
        # A small catalogue of rewards analogous to the wireframe
        "rewards": [
            {
                "id": 1,
                "name": "Gift Card",
                "description": "25$ Amazon gift card",
                "cost": 600,
                # Predefined redemption code for the gift card reward.  This
                # allows the admin to specify a specific code that students
                # will receive upon redemption instead of an auto-generated
                # code.  Codes can be any arbitrary string; here we choose
                # simple, memorable identifiers for demonstration purposes.
                "code": "GIFTCARD25"
            },
            {
                "id": 2,
                "name": "Free Coffee",
                "description": "Voucher for a free coffee at campus cafe",
                "cost": 150,
                "code": "FREECOFFEE"
            },
            {
                "id": 3,
                "name": "Laptop Stand",
                "description": "Ergonomic laptop stand",
                "cost": 500,
                "code": "LAPTOPSTAND"
            },
            {
                "id": 4,
                "name": "E‑Book Access",
                "description": "Access to premium e‑book library",
                "cost": 200,
                "code": "EBOOKACCESS"
            },
            {
                "id": 5,
                "name": "Discount Voucher",
                "description": "10% off training course",
                "cost": 300,
                "code": "DISCOUNT10"
            },
            {
                "id": 6,
                "name": "Exclusive Workshop",
                "description": "Invitation to special workshop",
                "cost": 400,
                "code": "WORKSHOP"
            }
        ],
        "redemptions": [],
        # List of notifications.  Each notification has an id, user_id,
        # message, read flag and timestamp.  Notifications are used to
        # inform users when bookings are created, cancelled, points are
        # awarded, etc.  They are delivered via the notifications API.
        "notifications": [],
        # Courses list for organising classes taught by instructors.
        "courses": [],
        # CSRF tokens for active sessions.  Each entry maps a token string to
        # a dictionary containing the associated user_id and an expiry
        # timestamp (ISO format).  Tokens are generated upon login and
        # validated on subsequent POST requests to mitigate CSRF attacks.
        "csrf_tokens": {},
        # Password reset tokens for the forgot/reset password workflow.  Each
        # token maps to a user_id and an expiry timestamp.  Tokens are
        # invalidated once used.
        "password_reset_tokens": {},
        # Simple audit log to track important actions.  Each entry is a
        # dictionary with fields: id, user_id, action, details and
        # timestamp.  Only admins can view the logs via the /api/audit_logs
        # endpoint.  Logs are appended whenever significant events occur
        # (bookings, cancellations, points awards, etc.).
        "audit_logs": []
    }


def _sqlite_blob_save_data(data: dict) -> None:
    """Persist data to disk."""
    with open(DATA_FILE, "w", encoding="utf-8") as fp:
        json.dump(data, fp, indent=2)

# -----------------------------------------------------------------------------
# SQLite integration override
#
# To support persistent storage without relying on the `data.json` file, the
# following code redefines the `save_data` and `load_data` functions to use a
# SQLite database.  The entire application state is stored as a single JSON
# blob in a table called `app_data`.  On startup the database is consulted; if
# no data is present we fall back to the original JSON seed loader.  These
# definitions override the earlier versions because they appear later in the
# module.

# The SQLite blob-based override originally aliased the JSON functions here.
# We remove these assignments because the relational persistence layer defines
# its own backups of the JSON functions when overriding load_data/save_data.

# Path to the SQLite database file located in the persistent storage directory.
# When the project is extracted from the ZIP archive, a default `data.db` is
# included alongside the server code.  On first run we copy that database
# into the persistent storage directory.  Subsequent runs reuse the
# persistent copy, ensuring that any data created at runtime (students,
# instructors, audit logs, etc.) is preserved across restarts.
DB_FILE = os.path.join(PERSIST_DIR, "data.db")
# DB_FILE now points directly to data.db in the project directory.
# No copy needed since PERSIST_DIR == BASE_DIR.

def save_data(data: dict) -> None:
    """
    Persist data to a SQLite database file instead of JSON. The entire state
    dictionary is stored as a single JSON blob in the `app_data` table. On
    subsequent updates the existing record (with id=1) is replaced using
    UPSERT logic.
    """
    json_str = json.dumps(data)
    # Open a connection to the database and ensure the table exists
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_data (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                json_data TEXT
            )
            """
        )
        # Insert or replace the single row using UPSERT logic (ON CONFLICT)
        conn.execute(
            """
            INSERT INTO app_data (id, json_data) VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET json_data=excluded.json_data
            """,
            (json_str,),
        )
        conn.commit()

def _sqlite_blob_load_data() -> dict:
    """
    Load persistent data from the SQLite database if available. Falls back to
    the original JSON-based data loader when the database does not exist or
    contains no record.
    """
    # Attempt to load from SQLite
    if os.path.exists(DB_FILE):
        try:
            with sqlite3.connect(DB_FILE) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS app_data (id INTEGER PRIMARY KEY CHECK (id = 1), json_data TEXT)"
                )
                cur = conn.execute("SELECT json_data FROM app_data WHERE id = 1")
                row = cur.fetchone()
                if row and row["json_data"]:
                    return json.loads(row["json_data"])
        except Exception:
            # fall back to JSON if any SQLite error occurs
            pass
    # default to original JSON-based loader
    return _json_load_data()


class RequestHandler(BaseHTTPRequestHandler):
    """Custom HTTP handler implementing API endpoints and static file serving."""

    # Set of allowed static file extensions and their corresponding content types
    MIME_TYPES = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8",
        ".ico": "image/x-icon"
    }

    def _set_headers(self, status: int = 200, content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        # Allow cross origin for demonstration; remove in production
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self) -> None:
        """Handle preflight CORS requests."""
        self._set_headers()

    # Helper to read JSON body
    def _read_json(self) -> dict:
        length = int(self.headers.get('Content-Length', 0))
        if length == 0:
            return {}
        try:
            body = self.rfile.read(length).decode('utf-8')
            return json.loads(body) if body else {}
        except Exception:
            return {}

    # Helper to validate password strength for signup/instructor creation.
    # Enforces minimum length of 6 characters, at least one uppercase letter and at least one
    # special character (non alphanumeric). Returns True if valid.
    def _password_valid(self, password: str) -> bool:
        if not password or len(password) < 6:
            return False
        has_upper = any(c.isupper() for c in password)
        has_special = any(not c.isalnum() for c in password)
        return has_upper and has_special

    # Password hashing using scrypt (bcrypt-equivalent, built into Python 3.6+,
    # OWASP-recommended).  Stored format: "bcrypt$<n>$<r>$<p>$<salt hex>$<hash hex>".
    # Legacy PBKDF2 and SHA256 hashes are still verified for backward compatibility
    # so existing users do not need to reset their passwords.
    def _hash_password(self, password: str) -> str:
        """Return a bcrypt-strength scrypt hash of the provided password."""
        salt = os.urandom(16)
        n, r, p = 16384, 8, 1          # OWASP-recommended scrypt parameters
        pwd_hash = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=n, r=r, p=p)
        return f"bcrypt${n}${r}${p}${salt.hex()}${pwd_hash.hex()}"

    def _verify_password(self, password: str, stored: str) -> bool:
        """Verify a plain password against a stored hash (bcrypt/scrypt, PBKDF2, or SHA256)."""
        if isinstance(stored, str):
            # New bcrypt/scrypt format: bcrypt$n$r$p$salt$hash
            if stored.startswith('bcrypt$'):
                try:
                    parts = stored.split('$')
                    n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
                    salt = bytes.fromhex(parts[4])
                    stored_hash = parts[5]
                    test_hash = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=n, r=r, p=p).hex()
                    return test_hash == stored_hash
                except Exception:
                    pass
            # Legacy PBKDF2 format: pbkdf2$iterations$salt$hash
            if stored.startswith('pbkdf2$'):
                try:
                    parts = stored.split('$')
                    iterations = int(parts[1])
                    salt = bytes.fromhex(parts[2])
                    stored_hash = parts[3]
                    test_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations).hex()
                    return test_hash == stored_hash
                except Exception:
                    pass
            # Legacy SHA256 hex
            if len(stored) == 64 and all(c in '0123456789abcdef' for c in stored.lower()):
                return hashlib.sha256(password.encode('utf-8')).hexdigest() == stored
        # Fallback: direct comparison
        return password == stored

    # CSRF token generation and validation
    def _generate_csrf_token(self, user_id: int, ttl_minutes: int = 60) -> str:
        """Generate a new CSRF token for the given user and store it."""
        token = os.urandom(24).hex()
        expiry = datetime.utcnow() + timedelta(minutes=ttl_minutes)
        # Ensure csrf_tokens storage exists
        self.server.data.setdefault('csrf_tokens', {})
        self.server.data['csrf_tokens'][token] = {
            'user_id': user_id,
            'expires': expiry.isoformat()
        }
        save_data(self.server.data)
        return token

    def _check_csrf(self, token: str, user_id: int) -> bool:
        """Validate the provided CSRF token for the given user id."""
        if not token:
            return False
        tokens = self.server.data.get('csrf_tokens', {})
        info = tokens.get(token)
        if not info:
            return False
        # Check user match and expiry
        if info.get('user_id') != user_id:
            return False
        expires = info.get('expires')
        try:
            if expires and datetime.utcnow() > datetime.fromisoformat(expires):
                # expired token
                return False
        except Exception:
            return False
        return True

    def _add_audit_log(self, user_id: int, action: str, details: str) -> None:
        """Append an entry to the audit log and persist immediately."""
        try:
            log_id = len(self.server.data.get('audit_logs', [])) + 1
            # Resolve username from user_id for display in admin panel
            user_obj = self._get_user(user_id)
            username = user_obj['username'] if user_obj else str(user_id)
            entry = {
                'id': log_id,
                'user_id': user_id,
                'username': username,
                'action': action,
                'details': details,
                'timestamp': datetime.utcnow().isoformat()
            }
            self.server.data.setdefault('audit_logs', []).append(entry)
            save_data(self.server.data)
        except Exception:
            pass

    def _add_notification(self, user_id: int, message: str) -> None:
        """
        Append a notification for the specified user.  Creates an entry in
        the shared data store with a unique id, unread status and a
        timestamp.  Notifications are persisted immediately to disk via
        save_data.
        """
        try:
            user_id_int = int(user_id)
        except Exception:
            return
        # Ensure notifications data structures exist
        notif_id = self.server.data['next_ids'].get('notification', 1)
        # Increment the counter for the next notification
        self.server.data['next_ids']['notification'] = notif_id + 1
        notif = {
            "id": notif_id,
            "user_id": user_id_int,
            "message": message,
            "read": False,
            "timestamp": datetime.utcnow().isoformat()
        }
        self.server.data.setdefault('notifications', []).append(notif)
        save_data(self.server.data)

    def _find_user(self, username: str) -> dict | None:
        for u in self.server.data["users"]:
            if u["username"] == username:
                return u
        return None

    def _get_user(self, user_id: int) -> dict | None:
        for u in self.server.data["users"]:
            if u["id"] == user_id:
                return u
        return None

    def _send_json(self, obj: dict, status: int = 200) -> None:
        self._set_headers(status)
        self.wfile.write(json.dumps(obj).encode('utf-8'))

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        data = self._read_json()

        # CSRF protection: for most POST requests we require a valid CSRF token
        # provided via the 'X-CSRF-Token' header or in the JSON body under
        # 'csrf_token'.  Exempt authentication and signup/reset endpoints.
        exempt_paths = {'/api/login', '/api/signup', '/api/forgot_password', '/api/reset_password'}
        if path not in exempt_paths:
            # Extract candidate user_id from common fields in the payload
            candidate_id = None
            for field in ('user_id', 'admin_id', 'instructor_id', 'student_id'):
                val = data.get(field)
                if val is not None:
                    candidate_id = val
                    break
            # If candidate_id is not None attempt csrf validation
            token = self.headers.get('X-CSRF-Token') or data.get('csrf_token')
            if not candidate_id or not self._check_csrf(token, candidate_id):
                self._send_json({"status": "error", "message": "CSRF token missing or invalid"}, status=403)
                return

        # Login endpoint
        if path == '/api/login':
            username = data.get('username')
            password = data.get('password')
            user = self._find_user(username)
            # Validate provided credentials using password verification
            if user and password and self._verify_password(password, user.get("password")):
                # Generate a CSRF token for this session and include it in the response
                csrf_token = self._generate_csrf_token(user['id'])
                # Return user info without password
                user_copy = {k: v for k, v in user.items() if k != 'password'}
                resp = {"status": "ok", "user": user_copy, "csrf_token": csrf_token}
                self._add_audit_log(user['id'], 'login', f"User {user['username']} logged in (role: {user['role']})")
                self._send_json(resp)
            else:
                self._send_json({"status": "error", "message": "Invalid credentials"}, status=401)
            return

        # Student signup endpoint: allow students to register with extended profile fields.
        if path == '/api/signup':
            username = data.get('username')
            password = data.get('password')
            confirm = data.get('confirm_password') or data.get('confirm')
            full_name = data.get('full_name')
            student_identifier = data.get('student_id')  # avoid confusion with numeric id
            email = data.get('email')
            department_id = data.get('department_id')
            agreed = data.get('agree_terms') or data.get('agreed_terms')
            # Basic validation
            if not username or not password or not full_name or not student_identifier or not email:
                self._send_json({"status": "error", "message": "All fields are required"}, status=400)
                return
            if confirm is None or password != confirm:
                self._send_json({"status": "error", "message": "Passwords do not match"}, status=400)
                return
            # enforce password policy
            if not self._password_valid(password):
                self._send_json({"status": "error", "message": "Password must be at least 6 characters and include uppercase and special character"}, status=400)
                return
            # ensure terms agreed
            if not agreed:
                self._send_json({"status": "error", "message": "You must agree to the terms and conditions"}, status=400)
                return
            # Check unique username
            if any(u['username'] == username for u in self.server.data['users']):
                self._send_json({"status": "error", "message": "Username already exists"}, status=400)
                return
            # Check unique email and student_id (string)
            if any((u.get('email') or '').lower() == email.lower() for u in self.server.data['users'] if u.get('email')):
                self._send_json({"status": "error", "message": "Email already in use"}, status=400)
                return
            if any((u.get('student_id') or '').lower() == student_identifier.lower() for u in self.server.data['users'] if u.get('student_id')):
                self._send_json({"status": "error", "message": "Student ID already in use"}, status=400)
                return
            # Validate department
            if department_id:
                try:
                    department_id = int(department_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid department id"}, status=400)
                    return
                if not any(d['id'] == department_id for d in self.server.data.get('departments', [])):
                    self._send_json({"status": "error", "message": "Department not found"}, status=404)
                    return
            else:
                department_id = None
            # Create user with hashed password and extended profile
            user_id = self.server.data['next_ids']['user']
            self.server.data['next_ids']['user'] += 1
            new_user = {
                "id": user_id,
                "username": username,
                "password": self._hash_password(password),
                "role": "student",
                "points": 0,
                "no_shows": 0,
                "suspended_until": None,
                "transactions": [],
                "department_id": department_id,
                "absences": {},
                "needs_password_change": False,
                # extended profile fields
                "full_name": full_name,
                "student_id": student_identifier,
                "email": email,
                "agreed_terms": True
            }
            self.server.data['users'].append(new_user)
            save_data(self.server.data)
            self._add_audit_log(user_id, 'signup', f"New student registered: {username} (email: {email}, student_id: {student_identifier})")
            # return user info without password
            resp_user = {k: v for k, v in new_user.items() if k != 'password'}
            self._send_json({"status": "ok", "user": resp_user})
            return

        # Forgot password: generate a reset token and notify user.  Accept either username or email.
        if path == '/api/forgot_password':
            identifier = data.get('username') or data.get('email')
            if not identifier:
                self._send_json({"status": "error", "message": "Username or email required"}, status=400)
                return
            # find user by username or email
            user = None
            for u in self.server.data['users']:
                if u.get('username') == identifier or (u.get('email') or '').lower() == identifier.lower():
                    user = u
                    break
            if not user:
                # do not reveal existence of user, but return ok
                self._send_json({"status": "ok"})
                return
            # Generate token with short expiry (30 minutes)
            token = os.urandom(24).hex()
            expiry = datetime.utcnow() + timedelta(minutes=30)
            self.server.data.setdefault('password_reset_tokens', {})[token] = {
                'user_id': user['id'],
                'expires': expiry.isoformat()
            }
            save_data(self.server.data)
            # In real deployment we would send email; here we return token for demonstration
            # Also log audit entry
            self._add_audit_log(user['id'], 'password_forgot', f"Password reset requested for user {user['username']}")
            self._send_json({"status": "ok", "token": token})
            return

        # Reset password: set new password using valid reset token.
        if path == '/api/reset_password':
            token = data.get('token')
            new_password = data.get('new_password')
            confirm = data.get('confirm_password') or data.get('confirm')
            if not token or not new_password or not confirm:
                self._send_json({"status": "error", "message": "token, new_password and confirm_password required"}, status=400)
                return
            if new_password != confirm:
                self._send_json({"status": "error", "message": "Passwords do not match"}, status=400)
                return
            # validate token
            info = self.server.data.get('password_reset_tokens', {}).get(token)
            if not info:
                self._send_json({"status": "error", "message": "Invalid or expired token"}, status=400)
                return
            try:
                expires = datetime.fromisoformat(info['expires'])
                if datetime.utcnow() > expires:
                    # expired
                    del self.server.data['password_reset_tokens'][token]
                    save_data(self.server.data)
                    self._send_json({"status": "error", "message": "Token expired"}, status=400)
                    return
            except Exception:
                self._send_json({"status": "error", "message": "Invalid token"}, status=400)
                return
            user_id = info['user_id']
            user = self._get_user(user_id)
            if not user:
                self._send_json({"status": "error", "message": "User not found"}, status=404)
                return
            # enforce password policy
            if not self._password_valid(new_password):
                self._send_json({"status": "error", "message": "Password must be at least 6 characters and include uppercase and special character"}, status=400)
                return
            user['password'] = self._hash_password(new_password)
            user['needs_password_change'] = False
            # invalidate token
            del self.server.data['password_reset_tokens'][token]
            save_data(self.server.data)
            # audit log
            self._add_audit_log(user_id, 'password_reset', f"Password reset for user {user['username']}")
            # return success
            self._send_json({"status": "ok"})
            return

        # Instructor creation endpoint (admin only)
        if path == '/api/add_instructor':
            admin_id = data.get('admin_id')
            username = data.get('username')
            # Admin may optionally supply a password, but we ignore it and use the default
            department_id = data.get('department_id')
            if not admin_id:
                self._send_json({"status": "error", "message": "Admin id required"}, status=400)
                return
            admin = self._get_user(admin_id)
            if not admin or admin['role'] != 'admin':
                self._send_json({"status": "error", "message": "Only admins can add instructors"}, status=403)
                return
            if not username:
                self._send_json({"status": "error", "message": "Username required"}, status=400)
                return
            if any(u['username'] == username for u in self.server.data['users']):
                self._send_json({"status": "error", "message": "Username already exists"}, status=400)
                return
            # Validate department
            if department_id:
                try:
                    department_id = int(department_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid department id"}, status=400)
                    return
                if not any(d['id'] == department_id for d in self.server.data.get('departments', [])):
                    self._send_json({"status": "error", "message": "Department not found"}, status=404)
                    return
            else:
                department_id = None
            # Assign a default password and require change on first login
            default_pwd = 'P@ssw0rd'
            hashed_default = self._hash_password(default_pwd)
            # Create instructor
            user_id = self.server.data['next_ids']['user']
            self.server.data['next_ids']['user'] += 1
            new_instr = {
                "id": user_id,
                "username": username,
                "password": hashed_default,
                "role": "instructor",
                "points": 0,
                "no_shows": 0,
                "suspended_until": None,
                "transactions": [],
                "department_id": department_id,
                "no_show_limit": 3,
                "needs_password_change": True
            }
            self.server.data['users'].append(new_instr)
            save_data(self.server.data)
            resp_user = {k: v for k, v in new_instr.items() if k != 'password'}
            self._send_json({"status": "ok", "user": resp_user})
            return

        # Add department (admin only)
        if path == '/api/add_department':
            admin_id = data.get('admin_id')
            name = data.get('name')
            if not admin_id or not name:
                self._send_json({"status": "error", "message": "Admin id and name required"}, status=400)
                return
            admin = self._get_user(admin_id)
            if not admin or admin['role'] != 'admin':
                self._send_json({"status": "error", "message": "Only admins can add departments"}, status=403)
                return
            # Check unique name
            if any(d['name'].lower() == name.lower() for d in self.server.data.get('departments', [])):
                self._send_json({"status": "error", "message": "Department already exists"}, status=400)
                return
            dept_id = self.server.data['next_ids'].get('department', len(self.server.data.get('departments', [])) + 1)
            self.server.data['next_ids']['department'] = dept_id + 1
            dept = {"id": dept_id, "name": name}
            self.server.data.setdefault('departments', []).append(dept)
            save_data(self.server.data)
            # Create an audit log entry for department creation
            try:
                self._add_audit_log(int(admin_id), 'department_create', f"Created department {name}")
            except Exception:
                pass
            self._send_json({"status": "ok", "department": dept})
            return

        # Deduct points from a student (instructor only). Requires a reason for deduction.
        if path == '/api/deduct_points':
            instructor_id = data.get('instructor_id')
            student_id = data.get('student_id')
            points = data.get('points')
            reason = data.get('reason')
            # Validate input
            try:
                pts = int(points)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid points"}, status=400)
                return
            if not reason or not str(reason).strip():
                self._send_json({"status": "error", "message": "Reason is required for point deduction"}, status=400)
                return
            instructor = self._get_user(instructor_id)
            if not instructor or instructor.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can deduct points"}, status=403)
                return
            student = self._get_user(student_id)
            if not student or student.get('role') != 'student':
                self._send_json({"status": "error", "message": "Student not found"}, status=404)
                return
            # Deduct points (points must be positive)
            if pts <= 0:
                self._send_json({"status": "error", "message": "Points must be positive"}, status=400)
                return
            student_points_before = student.get('points', 0)
            new_points = max(0, student_points_before - pts)
            student['points'] = new_points
            # Record transaction
            student.setdefault('transactions', []).append({
                "type": "debit",
                "amount": pts,
                "description": f"Deducted by instructor: {reason}",
                "timestamp": datetime.utcnow().isoformat()
            })
            save_data(self.server.data)
            # Record an audit log entry for the deduction so admins can trace point changes
            try:
                instr_name = instructor.get('username')
                stud_name = student.get('username')
                self._add_audit_log(int(instructor_id), 'deduct_points', f"Deducted {pts} points from {stud_name} for '{reason}'")
            except Exception:
                pass
            # Notify the student about the deduction
            try:
                instr_name = instructor.get('username')
                self._add_notification(student_id, f"{instr_name} deducted {pts} points: {reason}")
            except Exception:
                pass
            self._send_json({"status": "ok", "points": student['points']})
            return

        # Course creation (instructor only)
        if path == '/api/courses':
            instructor_id = data.get('instructor_id')
            name = data.get('name')
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can create courses"}, status=403)
                return
            if not name or not str(name).strip():
                self._send_json({"status": "error", "message": "Course name required"}, status=400)
                return
            # Ensure courses structure and next id exist
            if 'courses' not in self.server.data:
                self.server.data['courses'] = []
            if 'course' not in self.server.data['next_ids']:
                self.server.data['next_ids']['course'] = max([c.get('id', 0) for c in self.server.data['courses']] + [0]) + 1
            course_id = self.server.data['next_ids']['course']
            self.server.data['next_ids']['course'] = course_id + 1
            course = {
                "id": course_id,
                "name": name.strip(),
                "instructor_id": instructor_id,
                "students": []
            }
            self.server.data['courses'].append(course)
            save_data(self.server.data)
            # Record an audit log entry for course creation
            try:
                self._add_audit_log(int(instructor_id), 'course_create', f"Created course '{name.strip()}' with id {course_id}")
            except Exception:
                pass
            self._send_json({"status": "ok", "course": course})
            return

        # Add student to a course (instructor only)
        if path == '/api/courses/add_student':
            instructor_id = data.get('instructor_id')
            course_id = data.get('course_id')
            student_id = data.get('student_id')
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can add students to courses"}, status=403)
                return
            # Find course owned by this instructor
            course = None
            try:
                cid = int(course_id)
            except Exception:
                cid = None
            if 'courses' not in self.server.data:
                self.server.data['courses'] = []
            for c in self.server.data['courses']:
                if c['id'] == cid:
                    course = c
                    break
            if not course or course.get('instructor_id') != instructor_id:
                self._send_json({"status": "error", "message": "Course not found or not owned by instructor"}, status=404)
                return
            # Validate student
            stud = self._get_user(student_id)
            if not stud or stud.get('role') != 'student':
                self._send_json({"status": "error", "message": "Student not found"}, status=404)
                return
            # Add student if not present
            if student_id not in course['students']:
                course['students'].append(student_id)
                save_data(self.server.data)
                # Record an audit log entry for adding a student
                try:
                    stud = self._get_user(student_id)
                    stud_name = stud.get('username') if stud else str(student_id)
                    self._add_audit_log(int(instructor_id), 'course_add_student', f"Added student {stud_name} to course {course['id']}")
                except Exception:
                    pass
            self._send_json({"status": "ok", "course": course})
            return

        # Remove a student from a course (instructor only)
        if path == '/api/courses/remove_student':
            instructor_id = data.get('instructor_id')
            course_id = data.get('course_id')
            student_id = data.get('student_id')
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can remove students from courses"}, status=403)
                return
            # find course owned by instructor
            try:
                cid = int(course_id)
            except Exception:
                cid = None
            course = None
            if 'courses' not in self.server.data:
                self.server.data['courses'] = []
            for c in self.server.data['courses']:
                if c['id'] == cid:
                    course = c
                    break
            if not course or course.get('instructor_id') != instructor_id:
                self._send_json({"status": "error", "message": "Course not found or not owned by instructor"}, status=404)
                return
            # ensure student in course
            try:
                sid = int(student_id)
            except Exception:
                sid = None
            if sid is None or sid not in course.get('students', []):
                self._send_json({"status": "error", "message": "Student not found in course"}, status=404)
                return
            # remove student
            course['students'] = [s for s in course['students'] if s != sid]
            save_data(self.server.data)
            # Record an audit log entry for removing a student
            try:
                stud = self._get_user(sid)
                stud_name = stud.get('username') if stud else str(sid)
                self._add_audit_log(int(instructor_id), 'course_remove_student', f"Removed student {stud_name} from course {course['id']}")
            except Exception:
                pass
            self._send_json({"status": "ok", "course": course})
            return

        # Delete a course entirely (instructor only)
        if path == '/api/courses/delete':
            instructor_id = data.get('instructor_id')
            course_id = data.get('course_id')
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can delete courses"}, status=403)
                return
            try:
                cid = int(course_id)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid course id"}, status=400)
                return
            # find course
            course = None
            for c in self.server.data.get('courses', []):
                if c['id'] == cid:
                    course = c
                    break
            if not course or course.get('instructor_id') != instructor_id:
                self._send_json({"status": "error", "message": "Course not found or not owned by instructor"}, status=404)
                return
            # Remove all slots associated with this course
            course_slot_ids = [s['id'] for s in self.server.data.get('slots', []) if s.get('course_id') == cid]
            self.server.data['slots'] = [s for s in self.server.data.get('slots', []) if s.get('course_id') != cid]
            # Remove bookings tied to those slots
            if course_slot_ids:
                self.server.data['bookings'] = [b for b in self.server.data.get('bookings', []) if b['slot_id'] not in course_slot_ids]
            # Remove course from list
            self.server.data['courses'] = [c for c in self.server.data.get('courses', []) if c['id'] != cid]
            save_data(self.server.data)
            # Record an audit log entry for course deletion
            try:
                self._add_audit_log(int(instructor_id), 'course_delete', f"Deleted course {cid}")
            except Exception:
                pass
            self._send_json({"status": "ok"})
            return

        # Create multiple oral slots for a course (instructor only)
        if path == '/api/oral_slots':
            instructor_id = data.get('instructor_id')
            course_id = data.get('course_id')
            date = data.get('date')
            start_time = data.get('start_time')
            end_time = data.get('end_time')
            duration = data.get('duration')
            priority_duration = data.get('priority_duration', None)
            # Validate instructor
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can create oral slots"}, status=403)
                return
            # Validate course
            course = None
            try:
                cid = int(course_id)
            except Exception:
                cid = None
            if 'courses' not in self.server.data:
                self.server.data['courses'] = []
            for c in self.server.data['courses']:
                if c['id'] == cid:
                    course = c
                    break
            if not course or course.get('instructor_id') != instructor_id:
                self._send_json({"status": "error", "message": "Course not found or not owned by instructor"}, status=404)
                return
            # Validate required fields
            if not (date and start_time and end_time and duration):
                self._send_json({"status": "error", "message": "date, start_time, end_time and duration required"}, status=400)
                return
            try:
                dur = int(duration)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid duration"}, status=400)
                return
            if dur <= 0:
                self._send_json({"status": "error", "message": "Duration must be positive"}, status=400)
                return
            # Helper to convert HH:MM to total minutes
            def to_minutes(tstr):
                parts = tstr.split(':')
                return int(parts[0]) * 60 + int(parts[1])
            try:
                start_min = to_minutes(start_time)
                end_min = to_minutes(end_time)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid time format"}, status=400)
                return
            if start_min >= end_min:
                self._send_json({"status": "error", "message": "start_time must be before end_time"}, status=400)
                return
            # Determine priority duration in minutes
            try:
                priority_mins = int(priority_duration) if priority_duration is not None else None
                if priority_mins is not None and priority_mins <= 0:
                    priority_mins = None
            except Exception:
                priority_mins = None
            priority_until = None
            priority_students = []
            # Determine top students by points
            if course.get('students'):
                student_points = []
                for sid in course['students']:
                    stu = self._get_user(sid)
                    if stu and stu.get('role') == 'student':
                        student_points.append((sid, stu.get('points', 0)))
                student_points.sort(key=lambda x: x[1], reverse=True)
                priority_students = [sid for sid, _ in student_points[:10]]
            if priority_students:
                # default to 24 hours if not specified
                dur_min = priority_mins if priority_mins is not None else 1440
                priority_until_dt = datetime.utcnow() + timedelta(minutes=dur_min)
                priority_until = priority_until_dt.isoformat()
                # notify priority students
                try:
                    instr_name = instr.get('username')
                    course_name = course.get('name', '')
                    msg = f"Priority booking opened for oral exam for course {course_name} on {date}. Please book your slot before priority expires."
                    for sid in priority_students:
                        self._add_notification(sid, msg)
                except Exception:
                    pass
            # Create oral slots across the time range
            created_slots = []
            current = start_min
            while current + dur <= end_min:
                slot_id = self.server.data['next_ids']['slot']
                self.server.data['next_ids']['slot'] += 1
                s_start = current
                s_end = current + dur
                # Format minutes back to HH:MM
                def fmt(m):
                    h = m // 60
                    m2 = m % 60
                    return f"{h:02d}:{m2:02d}"
                slot = {
                    "id": slot_id,
                    "instructor_id": instructor_id,
                    "date": date,
                    "start_time": fmt(s_start),
                    "end_time": fmt(s_end),
                    "capacity": 1,
                    "type": "Oral",
                    "bookings": [],
                    "course_id": course_id,
                    "priority_students": priority_students,
                    "priority_until": priority_until
                }
                self.server.data.setdefault('slots', []).append(slot)
                created_slots.append(slot)
                current += dur
            save_data(self.server.data)
            self._send_json({"status": "ok", "slots": created_slots})
            return

        # Award points to student (instructor only)
        if path == '/api/award_points':
            instructor_id = data.get('instructor_id')
            student_id = data.get('student_id')
            points = data.get('points')
            description = data.get('description', 'Awarded points')
            try:
                points = int(points)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid points"}, status=400)
                return
            instructor = self._get_user(instructor_id)
            if not instructor or instructor['role'] != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can award points"}, status=403)
                return
            student = self._get_user(student_id)
            if not student or student['role'] != 'student':
                self._send_json({"status": "error", "message": "Student not found"}, status=404)
                return
            # Add points to student and record the transaction.
            # We also record an audit log entry so admins can trace awards.
            student['points'] += points
            student.setdefault('transactions', []).append({
                "type": "credit",
                "amount": points,
                "description": description,
                "timestamp": datetime.utcnow().isoformat()
            })
            save_data(self.server.data)
            # Create an audit log entry.  Include both instructor and student usernames.
            try:
                instr_name = instructor.get('username')
                stud_name = student.get('username')
                self._add_audit_log(int(instructor_id), 'award_points', f"Awarded {points} points to {stud_name}")
            except Exception:
                pass
            # Notify the student about the awarded points
            try:
                instr_name = instructor.get('username')
                self._add_notification(student_id, f"You received {points} points from {instr_name}")
            except Exception:
                pass
            self._send_json({"status": "ok", "points": student['points']})
            return

        # Set instructor no-show limit
        if path == '/api/set_no_show_limit':
            instructor_id = data.get('instructor_id')
            limit = data.get('limit')
            try:
                limit = int(limit)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid limit"}, status=400)
                return
            instr = self._get_user(instructor_id)
            if not instr or instr['role'] != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can set limit"}, status=403)
                return
            instr['no_show_limit'] = limit
            save_data(self.server.data)
            self._add_audit_log(int(instructor_id), 'set_no_show_limit', f"Instructor {instr['username']} set no-show limit to {limit}")
            self._send_json({"status": "ok", "no_show_limit": limit})
            return

        # Manage instructors (admin only): actions include edit username, deactivate, activate or delete
        if path == '/api/manage_instructor':
            admin_id = data.get('admin_id')
            instructor_id = data.get('instructor_id')
            action = data.get('action')
            # validate admin
            admin = self._get_user(admin_id)
            if not admin or admin.get('role') != 'admin':
                self._send_json({"status": "error", "message": "Only admins can manage instructors"}, status=403)
                return
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Instructor not found"}, status=404)
                return
            if action == 'deactivate':
                instr['is_active'] = False
                self._add_audit_log(admin_id, 'instructor_deactivate', f"Deactivated instructor {instr['username']}")
            elif action == 'activate':
                instr['is_active'] = True
                self._add_audit_log(admin_id, 'instructor_activate', f"Activated instructor {instr['username']}")
            elif action == 'delete':
                # remove instructor and any courses/slots they own
                self.server.data['users'] = [u for u in self.server.data['users'] if u['id'] != instructor_id]
                # remove courses and slots and bookings
                course_ids = []
                for c in list(self.server.data.get('courses', [])):
                    if c['instructor_id'] == instructor_id:
                        course_ids.append(c['id'])
                        self.server.data['courses'].remove(c)
                # remove slots
                slot_ids = [s['id'] for s in self.server.data.get('slots', []) if s['instructor_id'] == instructor_id]
                self.server.data['slots'] = [s for s in self.server.data.get('slots', []) if s['instructor_id'] != instructor_id]
                # remove bookings associated
                if slot_ids:
                    self.server.data['bookings'] = [b for b in self.server.data.get('bookings', []) if b['slot_id'] not in slot_ids]
                self._add_audit_log(admin_id, 'instructor_delete', f"Deleted instructor {instr['username']} and associated data")
            elif action == 'edit':
                new_username = data.get('username')
                if new_username and new_username != instr['username']:
                    if any(u['username'] == new_username for u in self.server.data['users']):
                        self._send_json({"status": "error", "message": "Username already exists"}, status=400)
                        return
                    instr['username'] = new_username
                    self._add_audit_log(admin_id, 'instructor_edit', f"Changed instructor username to {new_username}")
            else:
                self._send_json({"status": "error", "message": "Invalid action"}, status=400)
                return
            save_data(self.server.data)
            self._send_json({"status": "ok", "instructor": {k: v for k, v in instr.items() if k != 'password'}})
            return

        # Edit a reward (admin only)
        if path == '/api/rewards/edit':
            admin_id = data.get('admin_id')
            reward_id = data.get('reward_id')
            name = data.get('name')
            description = data.get('description')
            cost = data.get('cost')
            admin = self._get_user(admin_id)
            if not admin or admin['role'] != 'admin':
                self._send_json({"status": "error", "message": "Only admins can edit rewards"}, status=403)
                return
            reward = next((r for r in self.server.data.get('rewards', []) if r['id'] == reward_id), None)
            if not reward:
                self._send_json({"status": "error", "message": "Reward not found"}, status=404)
                return
            if name:
                reward['name'] = name
            if description:
                reward['description'] = description
            if cost is not None:
                try:
                    reward['cost'] = int(cost)
                except Exception:
                    self._send_json({"status": "error", "message": "Invalid cost"}, status=400)
                    return
            save_data(self.server.data)
            self._add_audit_log(admin_id, 'reward_edit', f"Edited reward {reward_id}")
            self._send_json({"status": "ok", "reward": reward})
            return

        # Delete a reward (admin only)
        if path == '/api/rewards/delete':
            admin_id = data.get('admin_id')
            reward_id = data.get('reward_id')
            admin = self._get_user(admin_id)
            if not admin or admin['role'] != 'admin':
                self._send_json({"status": "error", "message": "Only admins can delete rewards"}, status=403)
                return
            rewards_list = self.server.data.get('rewards', [])
            reward = next((r for r in rewards_list if r['id'] == reward_id), None)
            if not reward:
                self._send_json({"status": "error", "message": "Reward not found"}, status=404)
                return
            self.server.data['rewards'] = [r for r in rewards_list if r['id'] != reward_id]
            save_data(self.server.data)
            self._add_audit_log(admin_id, 'reward_delete', f"Deleted reward {reward_id}")
            self._send_json({"status": "ok"})
            return

        # Edit a slot (instructor only).  Allows changing date, start_time, end_time, capacity, type, mode and notes.
        if path == '/api/slots/edit':
            instructor_id = data.get('instructor_id')
            slot_id = data.get('slot_id')
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can edit slots"}, status=403)
                return
            slot = next((s for s in self.server.data.get('slots', []) if s['id'] == slot_id), None)
            if not slot or slot['instructor_id'] != instructor_id:
                self._send_json({"status": "error", "message": "Slot not found or not owned"}, status=404)
                return
            # Do not allow editing if bookings exist
            if slot['bookings']:
                self._send_json({"status": "error", "message": "Cannot edit slot with existing bookings"}, status=400)
                return
            for field in ('date', 'start_time', 'end_time', 'capacity', 'type', 'mode', 'notes'):
                if field in data and data[field] is not None:
                    # convert capacity to int
                    if field == 'capacity':
                        try:
                            slot[field] = int(data[field])
                        except Exception:
                            self._send_json({"status": "error", "message": "Invalid capacity"}, status=400)
                            return
                    else:
                        slot[field] = data[field]
            save_data(self.server.data)
            self._add_audit_log(instructor_id, 'slot_edit', f"Edited slot {slot_id}")
            self._send_json({"status": "ok", "slot": slot})
            return

        # Delete a slot (instructor only)
        if path == '/api/slots/delete':
            instructor_id = data.get('instructor_id')
            slot_id = data.get('slot_id')
            instr = self._get_user(instructor_id)
            if not instr or instr.get('role') != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can delete slots"}, status=403)
                return
            slot = next((s for s in self.server.data.get('slots', []) if s['id'] == slot_id), None)
            if not slot or slot['instructor_id'] != instructor_id:
                self._send_json({"status": "error", "message": "Slot not found or not owned"}, status=404)
                return
            # Remove any bookings associated
            booking_ids = slot.get('bookings', [])
            if booking_ids:
                self.server.data['bookings'] = [b for b in self.server.data.get('bookings', []) if b['id'] not in booking_ids]
            # Remove slot
            self.server.data['slots'] = [s for s in self.server.data.get('slots', []) if s['id'] != slot_id]
            save_data(self.server.data)
            self._add_audit_log(instructor_id, 'slot_delete', f"Deleted slot {slot_id}")
            self._send_json({"status": "ok"})
            return

        # Cancel booking with reason (student)
        if path == '/api/cancel_booking':
            user_id = data.get('user_id')
            booking_id = data.get('booking_id')
            reason = data.get('reason', '')
            user = self._get_user(user_id)
            if not user or user['role'] != 'student':
                self._send_json({"status": "error", "message": "Only students can cancel"}, status=403)
                return
            booking = next((b for b in self.server.data['bookings'] if b['id'] == booking_id), None)
            if not booking:
                self._send_json({"status": "error", "message": "Booking not found"}, status=404)
                return
            if booking['student_id'] != user_id:
                self._send_json({"status": "error", "message": "Not your booking"}, status=403)
                return
            if booking['status'] != 'booked':
                self._send_json({"status": "error", "message": f"Cannot cancel booking with status {booking['status']}"}, status=400)
                return
            # update booking
            booking['status'] = 'cancelled'
            booking['cancel_reason'] = reason
            # remove from slot bookings list
            slot = next(s for s in self.server.data['slots'] if s['id'] == booking['slot_id'])
            if booking_id in slot['bookings']:
                slot['bookings'].remove(booking_id)
            save_data(self.server.data)
            # Add notifications for cancellation to student and instructor
            try:
                # slot already defined
                date = slot['date']
                start = slot['start_time']
                instr_user = self._get_user(slot['instructor_id'])
                student_name = user.get('username')
                instr_name = instr_user.get('username') if instr_user else ''
                # notify student
                self._add_notification(user_id, f"You cancelled your booking on {date} {start}")
                # notify instructor
                if instr_user:
                    self._add_notification(instr_user['id'], f"{student_name} cancelled a booking on {date} {start}")
            except Exception:
                pass
            self._send_json({"status": "ok"})
            return

        # Set department for a user (admin only)
        if path == '/api/set_department':
            admin_id = data.get('admin_id')
            user_id = data.get('user_id')
            dept_id = data.get('department_id')
            if not admin_id or not user_id or not dept_id:
                self._send_json({"status": "error", "message": "admin_id, user_id and department_id required"}, status=400)
                return
            admin = self._get_user(admin_id)
            if not admin or admin['role'] != 'admin':
                self._send_json({"status": "error", "message": "Only admins can set department"}, status=403)
                return
            try:
                dept_id = int(dept_id)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid department id"}, status=400)
                return
            user = self._get_user(user_id)
            if not user:
                self._send_json({"status": "error", "message": "User not found"}, status=404)
                return
            # ensure department exists
            if not any(d['id'] == dept_id for d in self.server.data.get('departments', [])):
                self._send_json({"status": "error", "message": "Department not found"}, status=404)
                return
            user['department_id'] = dept_id
            save_data(self.server.data)
            dept_name = next((d['name'] for d in self.server.data.get('departments', []) if d['id'] == dept_id), str(dept_id))
            self._add_audit_log(int(admin_id), 'set_department', f"Admin assigned {user['username']} to department '{dept_name}'")
            resp = {k: v for k, v in user.items() if k != 'password'}
            self._send_json({"status": "ok", "user": resp})
            return

        # Create new slot (instructor)
        if path == '/api/slots':
            instructor_id = data.get('instructor_id')
            user = self._get_user(instructor_id)
            if not user or user["role"] != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can create slots"}, status=403)
                return
            # Validate fields
            date = data.get('date')
            start_time = data.get('start_time')
            end_time = data.get('end_time')
            capacity = data.get('capacity', 1)
            slot_type = data.get('type', 'Office Hours')
            if not (date and start_time and end_time):
                self._send_json({"status": "error", "message": "Missing required fields"}, status=400)
                return
            # Create new slot
            slot_id = self.server.data["next_ids"]["slot"]
            self.server.data["next_ids"]["slot"] += 1
            slot = {
                "id": slot_id,
                "instructor_id": instructor_id,
                "date": date,
                "start_time": start_time,
                "end_time": end_time,
                "capacity": capacity,
                "type": slot_type,
                "bookings": []
            }
            self.server.data["slots"].append(slot)
            save_data(self.server.data)
            # Record an audit log entry for slot creation
            try:
                instr_name = user.get('username') if user else ''
                self._add_audit_log(int(instructor_id), 'slot_create', f"Created slot {slot_id} on {date} {start_time}-{end_time}")
            except Exception:
                pass
            self._send_json({"status": "ok", "slot": slot})
            return

        # Book a slot (student)
        if path == '/api/bookings':
            user_id = data.get('user_id')
            slot_id = data.get('slot_id')
            user = self._get_user(user_id)
            if not user or user["role"] != 'student':
                self._send_json({"status": "error", "message": "Only students can book slots"}, status=403)
                return
            # Check suspension
            suspended_until = user.get('suspended_until')
            if suspended_until:
                if suspended_until and suspended_until > datetime.utcnow().isoformat():
                    self._send_json({"status": "error", "message": "Account suspended until {}".format(suspended_until)}, status=403)
                    return
                else:
                    # suspension expired
                    user['suspended_until'] = None
            # Find slot
            slot = next((s for s in self.server.data['slots'] if s['id'] == slot_id), None)
            if not slot:
                self._send_json({"status": "error", "message": "Slot not found"}, status=404)
                return
            # Enforce priority booking restrictions: if the slot has a priority window and
            # the requesting student is not among the priority_students, block booking
            priority_until = slot.get('priority_until')
            if priority_until:
                try:
                    pu_dt = datetime.fromisoformat(priority_until)
                    if datetime.utcnow() < pu_dt and user_id not in slot.get('priority_students', []):
                        self._send_json({"status": "error", "message": "Priority booking is still active for top students"}, status=403)
                        return
                except Exception:
                    pass
            # Check capacity
            if len(slot['bookings']) >= slot['capacity']:
                self._send_json({"status": "error", "message": "Slot full"}, status=400)
                return
            # Prevent double booking in same slot
            for b_id in slot['bookings']:
                booking = next(b for b in self.server.data['bookings'] if b['id'] == b_id)
                if booking['student_id'] == user_id and booking['status'] == 'booked':
                    self._send_json({"status": "error", "message": "Already booked this slot"}, status=400)
                    return
            # Check time conflict with existing bookings
            # For simplicity we only check same date/time overlap exactly
            for b in self.server.data['bookings']:
                if b['student_id'] == user_id and b['status'] == 'booked':
                    b_slot = next(s for s in self.server.data['slots'] if s['id'] == b['slot_id'])
                    if b_slot['date'] == slot['date'] and b_slot['start_time'] == slot['start_time']:
                        self._send_json({"status": "error", "message": "Time conflict with another booking"}, status=400)
                        return
            # Create booking
            booking_id = self.server.data["next_ids"]["booking"]
            self.server.data["next_ids"]["booking"] += 1
            booking = {
                "id": booking_id,
                "slot_id": slot_id,
                "student_id": user_id,
                "status": "booked",
                "timestamp": datetime.utcnow().isoformat()
            }
            self.server.data['bookings'].append(booking)
            slot['bookings'].append(booking_id)
            save_data(self.server.data)
            # Record an audit log entry for booking creation
            try:
                stud_name = user.get('username')
                self._add_audit_log(int(user_id), 'booking_create', f"Booked slot {slot_id} on {slot['date']} {slot['start_time']}")
            except Exception:
                pass
            # Notify the student and instructor of the new booking
            try:
                instr = self._get_user(slot['instructor_id'])
                student_name = user.get('username')
                instr_name = instr.get('username') if instr else ''
                date = slot['date']
                start = slot['start_time']
                self._add_notification(user_id, f"Booking confirmed with {instr_name} on {date} {start}")
                if instr:
                    self._add_notification(instr['id'], f"{student_name} booked a slot on {date} {start}")
            except Exception:
                pass
            self._send_json({"status": "ok", "booking": booking})
            return

        # Mark attendance (instructor)
        if path == '/api/attendance':
            booking_id = data.get('booking_id')
            attended = data.get('attended')
            instructor_id = data.get('instructor_id')
            instructor = self._get_user(instructor_id)
            if not instructor or instructor['role'] != 'instructor':
                self._send_json({"status": "error", "message": "Only instructors can mark attendance"}, status=403)
                return
            booking = next((b for b in self.server.data['bookings'] if b['id'] == booking_id), None)
            if not booking:
                self._send_json({"status": "error", "message": "Booking not found"}, status=404)
                return
            # Check if this booking belongs to a slot owned by instructor
            slot = next(s for s in self.server.data['slots'] if s['id'] == booking['slot_id'])
            if slot['instructor_id'] != instructor_id:
                self._send_json({"status": "error", "message": "Cannot mark attendance for slot you do not own"}, status=403)
                return
            # Already marked?
            if booking['status'] in ('attended', 'no-show'):
                self._send_json({"status": "error", "message": "Attendance already recorded"}, status=400)
                return
            student = self._get_user(booking['student_id'])
            if attended:
                booking['status'] = 'attended'
                # Award points (example: 10 points per attendance)
                award_points = data.get('points', 10)
                student['points'] += award_points
                student['transactions'].append({
                    "type": "credit",
                    "amount": award_points,
                    "description": f"Attended session on {slot['date']} {slot['start_time']}",
                    "timestamp": datetime.utcnow().isoformat()
                })
            else:
                booking['status'] = 'no-show'
                # Increment no-show count
                student['no_shows'] = student.get('no_shows', 0) + 1
                # Increment absences per instructor
                absences = student.get('absences', {})
                absences[str(instructor_id)] = absences.get(str(instructor_id), 0) + 1
                student['absences'] = absences
                # Determine suspension threshold
                limit = instructor.get('no_show_limit', 3)
                if absences[str(instructor_id)] >= limit:
                    # Suspend for 7 days by default
                    suspend_until_date = datetime.utcnow() + timedelta(days=7)
                    student['suspended_until'] = suspend_until_date.isoformat()
            # Persist changes before logging and notifications
            save_data(self.server.data)
            # Record an audit log entry for attendance marking
            try:
                student_name = student.get('username')
                if attended:
                    self._add_audit_log(int(instructor_id), 'attendance_mark_attended', f"Marked booking {booking_id} as attended for {student_name}")
                else:
                    self._add_audit_log(int(instructor_id), 'attendance_mark_no_show', f"Marked booking {booking_id} as no-show for {student_name}")
            except Exception:
                pass
            # Send notifications about attendance status
            try:
                instr_name = instructor.get('username')
                student_name = student.get('username')
                date = slot['date']
                start = slot['start_time']
                if attended:
                    # Student attended
                    self._add_notification(student['id'], f"You attended session with {instr_name} on {date} {start}")
                    self._add_notification(instructor_id, f"{student_name} attended your session on {date} {start}")
                else:
                    # No show
                    self._add_notification(student['id'], f"You were marked absent for session with {instr_name} on {date} {start}")
                    # If suspension occurs, include message
                    abs_count = student['absences'].get(str(instructor_id), 0)
                    limit = instructor.get('no_show_limit', 3)
                    if abs_count >= limit:
                        self._add_notification(student['id'], f"Your account has been suspended until {student['suspended_until']}")
            except Exception:
                pass
            self._send_json({"status": "ok", "booking": booking, "student": {k: v for k, v in student.items() if k != 'password'}})
            return

        # Redeem reward (student)
        if path == '/api/redeem':
            """
            Redeem a reward using points.  Only students can redeem rewards.

            The request must include a user_id for the student and a reward_id for
            the reward being redeemed.  Both identifiers are validated and
            converted to integers.  The reward cost is compared against the
            student's current points balance (converted to an integer).  If
            insufficient points are available, the operation is aborted and
            returns an error.  Otherwise points are deducted, a redemption
            record is created and persisted, a corresponding transaction is
            appended to the user's history, an audit log entry is recorded and
            a redemption code is returned.  The code will either be a
            pre-defined code provided by the admin when creating the reward or
            a newly generated random code.  The response includes the updated
            points balance and the code for display in the front-end.
            """
            user_id = data.get('user_id')
            reward_id = data.get('reward_id')
            # Validate and coerce identifiers to integers.  Any failure here
            # results in an error response.
            try:
                user_id_int = int(user_id) if user_id is not None else None
                reward_id_int = int(reward_id) if reward_id is not None else None
            except Exception:
                self._send_json({"status": "error", "message": "Invalid identifiers"}, status=400)
                return
            # Look up the student.  Only students may redeem rewards.
            user = self._get_user(user_id_int)
            if not user or user.get('role') != 'student':
                self._send_json({"status": "error", "message": "Only students can redeem rewards"}, status=403)
                return
            # Find the requested reward
            reward = next((r for r in self.server.data['rewards'] if r['id'] == reward_id_int), None)
            if not reward:
                self._send_json({"status": "error", "message": "Reward not found"}, status=404)
                return
            # Ensure reward cost is treated as an integer
            try:
                reward_cost = int(reward.get('cost', 0))
            except Exception:
                self._send_json({"status": "error", "message": "Invalid reward cost"}, status=500)
                return
            # Convert the user's points balance to an integer for proper comparison
            try:
                user_points = int(user.get('points', 0))
            except Exception:
                user_points = 0
            # Check if the student has enough points.  We use < to allow exact
            # redemption when points equal cost.
            if user_points < reward_cost:
                self._send_json({"status": "error", "message": "Insufficient points"}, status=400)
                return
            # Deduct the points from the student's balance
            user['points'] = user_points - reward_cost
            # Create a new redemption record with a unique id
            redemption_id = self.server.data['next_ids']['redemption']
            self.server.data['next_ids']['redemption'] = redemption_id + 1
            redemption = {
                "id": redemption_id,
                "reward_id": reward_id_int,
                "student_id": user_id_int,
                # store ISO timestamp
                "redeemed_at": datetime.utcnow().isoformat()
            }
            # Append redemption to in-memory store
            self.server.data.setdefault('redemptions', []).append(redemption)
            # Record a debit transaction on the student's history
            user.setdefault('transactions', []).append({
                "type": "debit",
                "amount": reward_cost,
                "description": f"Redeemed {reward['name']}",
                "timestamp": datetime.utcnow().isoformat()
            })
            # Persist changes to disk
            save_data(self.server.data)
            # Record an audit log for the redemption
            try:
                self._add_audit_log(user_id_int, 'reward_redeem', f"Redeemed {reward['name']} (id {reward_id_int}) costing {reward_cost} points")
            except Exception:
                pass
            # Determine the redemption code.  Use the admin-provided code if
            # available; otherwise generate a secure random code.  The code
            # will be returned to the client for display in a popup.  Note
            # that reward['code'] is not persisted in the database but is
            # stored on the reward object in memory and in JSON.
            import secrets, string
            if reward.get('code'):
                code = str(reward['code'])
            else:
                alphabet = string.ascii_uppercase + string.digits
                code = ''.join(secrets.choice(alphabet) for _ in range(10))
            # Save the code on the redemption record (so it can be displayed
            # later if needed).  This does not modify the reward object.
            redemption['code'] = code
            # Respond with updated points and the redemption code
            response = {
                "status": "ok",
                "redemption": redemption,
                "points": user['points'],
                "code": code
            }
            self._send_json(response)
            return

        # Admin adds a reward
        if path == '/api/rewards':
            admin_id = data.get('admin_id')
            admin = self._get_user(admin_id)
            if not admin or admin['role'] != 'admin':
                self._send_json({"status": "error", "message": "Only admins can add rewards"}, status=403)
                return
            name = data.get('name')
            description = data.get('description')
            cost = data.get('cost')
            code = data.get('code')
            if not name or not cost:
                self._send_json({"status": "error", "message": "Missing reward details"}, status=400)
                return
            reward_id = self.server.data['next_ids']['reward']
            self.server.data['next_ids']['reward'] += 1
            reward = {
                "id": reward_id,
                "name": name,
                "description": description or '',
                "cost": cost
            }
            # include code if provided
            if code:
                reward['code'] = code
            self.server.data['rewards'].append(reward)
            save_data(self.server.data)
            # Record an audit log entry for reward creation
            try:
                self._add_audit_log(int(admin_id), 'reward_create', f"Created reward {name} with cost {cost}")
            except Exception:
                pass
            self._send_json({"status": "ok", "reward": reward})
            return

        # Change password for a user
        if path == '/api/change_password':
            user_id = data.get('user_id')
            current = data.get('current_password')
            new_pass = data.get('new_password')
            if not user_id or not new_pass:
                self._send_json({"status": "error", "message": "user_id and new_password required"}, status=400)
                return
            try:
                user_id_int = int(user_id)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid user id"}, status=400)
                return
            user = self._get_user(user_id_int)
            if not user:
                self._send_json({"status": "error", "message": "User not found"}, status=404)
                return
            # Validate new password policy
            if not self._password_valid(new_pass):
                self._send_json({"status": "error", "message": "Password must be at least 6 characters and include uppercase and special character"}, status=400)
                return
            # If the user has a current password stored and does not need forced change,
            # verify the provided current password matches
            if not user.get('needs_password_change', False):
                if not current or not self._verify_password(current, user.get('password')):
                    self._send_json({"status": "error", "message": "Current password incorrect"}, status=403)
                    return
            # Update password to hashed value and clear the flag
            user['password'] = self._hash_password(new_pass)
            user['needs_password_change'] = False
            save_data(self.server.data)
            self._add_audit_log(user_id_int, 'change_password', f"User {user['username']} changed their password")
            # Return updated user (without password)
            updated = {k: v for k, v in user.items() if k != 'password'}
            self._send_json({"status": "ok", "user": updated})
            return

        # Mark notifications as read
        if path == '/api/notifications/mark':
            user_id = data.get('user_id')
            notif_id = data.get('notification_id')
            if not user_id:
                self._send_json({"status": "error", "message": "user_id required"}, status=400)
                return
            try:
                uid = int(user_id)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid user id"}, status=400)
                return
            notifications = self.server.data.get('notifications', [])
            marked_count = 0
            if notif_id:
                try:
                    nid = int(notif_id)
                except Exception:
                    self._send_json({"status": "error", "message": "Invalid notification id"}, status=400)
                    return
                for notif in notifications:
                    if notif['id'] == nid and notif['user_id'] == uid:
                        notif['read'] = True
                        marked_count = 1
                        break
            else:
                # Mark all notifications for this user
                for notif in notifications:
                    if notif['user_id'] == uid:
                        notif['read'] = True
                        marked_count += 1
            save_data(self.server.data)
            self._send_json({"status": "ok", "marked": marked_count})
            return

        # Unhandled POST
        self._send_json({"status": "error", "message": "Not found"}, status=404)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        # Cancel booking
        if path.startswith('/api/bookings/'):
            try:
                booking_id = int(path.split('/')[-1])
            except ValueError:
                self._send_json({"status": "error", "message": "Invalid booking id"}, status=400)
                return
            # find booking
            booking = next((b for b in self.server.data['bookings'] if b['id'] == booking_id), None)
            if not booking:
                self._send_json({"status": "error", "message": "Booking not found"}, status=404)
                return
            if booking['status'] != 'booked':
                self._send_json({"status": "error", "message": "Cannot cancel booking with status {}".format(booking['status'])}, status=400)
                return
            # update status
            booking['status'] = 'cancelled'
            # remove from slot's bookings list
            slot = next(s for s in self.server.data['slots'] if s['id'] == booking['slot_id'])
            if booking_id in slot['bookings']:
                slot['bookings'].remove(booking_id)
            save_data(self.server.data)
            # Record an audit log entry for booking cancellation
            try:
                self._add_audit_log(int(booking['student_id']), 'booking_cancel', f"Cancelled booking {booking_id} for slot {booking['slot_id']}")
            except Exception:
                pass
            self._send_json({"status": "ok"})
            return
        # Unhandled delete
        self._send_json({"status": "error", "message": "Not found"}, status=404)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        # Admin audit logs
        if path == '/api/audit_logs':
            admin_id = query.get('admin_id', [None])[0]
            admin = None
            try:
                if admin_id is not None:
                    admin = self._get_user(int(admin_id))
            except Exception:
                admin = None
            if not admin or admin.get('role') != 'admin':
                self._send_json({"status": "error", "message": "Only admins can view audit logs"}, status=403)
                return
            logs = self.server.data.get('audit_logs', [])
            self._send_json({"status": "ok", "logs": list(reversed(logs))})
            return

        # List slots (optionally filter by instructor, department, course or student)
        if path == '/api/slots':
            instructor_id = query.get('instructor_id', [None])[0]
            department_id = query.get('department_id', [None])[0]
            course_id = query.get('course_id', [None])[0]
            student_id_param = query.get('student_id', [None])[0]
            slots = self.server.data['slots']
            # optionally filter by instructor id
            if instructor_id is not None:
                try:
                    iid = int(instructor_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid instructor id"}, status=400)
                    return
                slots = [s for s in slots if s['instructor_id'] == iid]
            # optionally filter by department id (match instructor department)
            if department_id is not None:
                try:
                    dept_id = int(department_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid department id"}, status=400)
                    return
                # Determine instructors in that department
                instr_ids = [u['id'] for u in self.server.data['users'] if u['role'] == 'instructor' and u.get('department_id') == dept_id]
                slots = [s for s in slots if s['instructor_id'] in instr_ids]
            # optionally filter by course id
            if course_id is not None:
                try:
                    cid = int(course_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid course id"}, status=400)
                    return
                slots = [s for s in slots if s.get('course_id') == cid]
            # optionally filter by student id: include slots belonging to the student's courses
            if student_id_param is not None:
                try:
                    sid = int(student_id_param)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid student id"}, status=400)
                    return
                # Determine course IDs that this student belongs to
                course_ids = [c['id'] for c in self.server.data.get('courses', []) if sid in c.get('students', [])]
                # Show slots with no course (general office hours) or belonging to student's courses
                slots = [s for s in slots if (s.get('course_id') is None) or (s.get('course_id') in course_ids)]
            # Build result list with remaining capacity and instructor info
            result = []
            for s in slots:
                # compute booked count for booked status only
                remaining = s['capacity'] - len([
                    b for b in s['bookings']
                    if next(
                        x for x in self.server.data['bookings'] if x['id'] == b
                    )['status'] == 'booked'
                ])
                obj = s.copy()
                obj['remaining'] = remaining
                # attach instructor name and sanitized instructor object
                try:
                    instr = next(
                        (u for u in self.server.data['users']
                         if u['id'] == s['instructor_id'] and u['role'] == 'instructor'),
                        None
                    )
                except Exception:
                    instr = None
                if instr:
                    obj['instructor_name'] = instr.get('username')
                    sanitized_instructor = {
                        k: v for k, v in instr.items()
                        if k not in ('password', 'transactions')
                    }
                    obj['instructor'] = sanitized_instructor
                result.append(obj)
            self._send_json({"status": "ok", "slots": result})
            return

        # List bookings
        if path == '/api/bookings':
            user_id = query.get('user_id', [None])[0]
            instructor_id = query.get('instructor_id', [None])[0]
            bookings = self.server.data['bookings']
            result = []
            if user_id:
                try:
                    uid = int(user_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid user id"}, status=400)
                    return
                result = [b for b in bookings if b['student_id'] == uid]
            elif instructor_id:
                try:
                    iid = int(instructor_id)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid instructor id"}, status=400)
                    return
                # Bookings for slots owned by this instructor.
                result = [
                    b for b in bookings
                    if next(
                        (s for s in self.server.data['slots'] if s['id'] == b['slot_id']),
                        None
                    ) and next(
                        s for s in self.server.data['slots'] if s['id'] == b['slot_id']
                    )['instructor_id'] == iid
                ]
            else:
                result = bookings

            # Attach slot details, instructor info and student info for every response,
            # including filtered requests used by /schedule and /manage.
            enriched = []
            for b in result:
                slot = next(
                    (s for s in self.server.data['slots'] if s['id'] == b['slot_id']),
                    None
                )
                if not slot:
                    continue
                slot_copy = slot.copy()
                try:
                    instr = next(
                        (u for u in self.server.data['users']
                         if u['id'] == slot['instructor_id'] and u['role'] == 'instructor'),
                        None
                    )
                except Exception:
                    instr = None
                if instr:
                    slot_copy['instructor_name'] = instr.get('username')
                    sanitized_instructor = {
                        k: v for k, v in instr.items()
                        if k not in ('password', 'transactions')
                    }
                    slot_copy['instructor'] = sanitized_instructor
                student = next(
                    (u for u in self.server.data['users'] if u['id'] == b['student_id']),
                    None
                )
                sanitized_student = None
                if student:
                    sanitized_student = {
                        k: v for k, v in student.items()
                        if k not in ('password', 'transactions')
                    }
                enriched.append({**b, "slot": slot_copy, "student": sanitized_student})

            self._send_json({"status": "ok", "bookings": enriched})
            return

        # List departments
        if path == '/api/departments':
            self._send_json({"status": "ok", "departments": self.server.data.get('departments', [])})
            return

        # List courses for instructor or student
        if path == '/api/courses':
            instructor_id_param = query.get('instructor_id', [None])[0]
            student_id_param = query.get('student_id', [None])[0]
            courses = self.server.data.get('courses', [])
            result = courses
            if instructor_id_param is not None:
                try:
                    iid = int(instructor_id_param)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid instructor id"}, status=400)
                    return
                result = [c for c in courses if c.get('instructor_id') == iid]
            elif student_id_param is not None:
                try:
                    sid = int(student_id_param)
                except ValueError:
                    self._send_json({"status": "error", "message": "Invalid student id"}, status=400)
                    return
                result = [c for c in courses if sid in c.get('students', [])]
            self._send_json({"status": "ok", "courses": result})
            return

        # List users (optional role filter) - admin only
        if path == '/api/users':
            role = query.get('role', [None])[0]
            # Optionally filter by role
            users = self.server.data['users']
            if role:
                users = [u for u in users if u['role'] == role]
            # sanitize (remove password)
            sanitized = []
            for u in users:
                obj = {k: v for k, v in u.items() if k != 'password'}
                sanitized.append(obj)
            self._send_json({"status": "ok", "users": sanitized})
            return

        # List rewards
        if path == '/api/rewards':
            self._send_json({"status": "ok", "rewards": self.server.data['rewards']})
            return

        # Points and transactions for a user
        if path == '/api/points':
            user_id = query.get('user_id', [None])[0]
            if not user_id:
                self._send_json({"status": "error", "message": "User id required"}, status=400)
                return
            try:
                uid = int(user_id)
            except ValueError:
                self._send_json({"status": "error", "message": "Invalid user id"}, status=400)
                return
            user = self._get_user(uid)
            if not user:
                self._send_json({"status": "error", "message": "User not found"}, status=404)
                return
            self._send_json({"status": "ok", "points": user['points'], "transactions": user['transactions']})
            return

        # List notifications for a user
        if path == '/api/notifications':
            user_id = query.get('user_id', [None])[0]
            if not user_id:
                self._send_json({"status": "error", "message": "User id required"}, status=400)
                return
            try:
                uid = int(user_id)
            except Exception:
                self._send_json({"status": "error", "message": "Invalid user id"}, status=400)
                return
            # Optional unread filter: if unread=true return only unread notifications
            unread_param = query.get('unread', [None])[0]
            notifications = [n for n in self.server.data.get('notifications', []) if n['user_id'] == uid]
            if unread_param is not None:
                unread = unread_param.lower() in ('1', 'true', 'yes')
                if unread:
                    notifications = [n for n in notifications if not n.get('read', False)]
            # Sort by timestamp descending
            notifications_sorted = sorted(notifications, key=lambda n: n.get('timestamp', ''), reverse=True)
            self._send_json({"status": "ok", "notifications": notifications_sorted})
            return

        # Serve static files
        if path == '/' or path == '':
            file_path = os.path.join(BASE_DIR, 'frontend', 'index.html')
        else:
            # Remove leading slash
            rel_path = path.lstrip('/')
            # default to frontend directory
            file_path = os.path.join(BASE_DIR, 'frontend', rel_path)
        # Normalise and prevent directory traversal
        file_path = os.path.normpath(file_path)
        if not file_path.startswith(os.path.join(BASE_DIR, 'frontend')):
            self._send_json({"status": "error", "message": "Not found"}, status=404)
            return
        if not os.path.exists(file_path):
            # fallback to index for client side routing
            file_path = os.path.join(BASE_DIR, 'frontend', 'index.html')
        # Determine mime type
        _, ext = os.path.splitext(file_path)
        mime = self.MIME_TYPES.get(ext, 'application/octet-stream')
        try:
            with open(file_path, 'rb') as f:
                content = f.read()
            self._set_headers(200, mime)
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception:
            try:
                self._send_json({"status": "error", "message": "Failed to read file"}, status=500)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return


class SmartServer(ThreadingHTTPServer):
    """HTTP server that stores shared data."""
    daemon_threads = True

    def __init__(self, server_address, handler_class=RequestHandler, data=None):
        super().__init__(server_address, handler_class)
        # Attach persistent data to server instance
        self.data = data if data is not None else load_data()
        # Ensure new structures exist for CSRF, password reset tokens and audit logs
        if 'csrf_tokens' not in self.data or not isinstance(self.data.get('csrf_tokens'), dict):
            self.data['csrf_tokens'] = {}
        if 'password_reset_tokens' not in self.data or not isinstance(self.data.get('password_reset_tokens'), dict):
            self.data['password_reset_tokens'] = {}
        if 'audit_logs' not in self.data or not isinstance(self.data.get('audit_logs'), list):
            self.data['audit_logs'] = []


def run_server(host: str = None, port: int = None) -> None:
    """Entry point to start the HTTP server."""
    host = host or os.environ.get('HOST', '')
    try:
        port = int(port or os.environ.get('PORT', 8000))
    except Exception:
        port = 8000
    data = load_data()
    httpd = SmartServer((host, port), RequestHandler, data=data)
    print(f"Serving on {host or 'localhost'}:{port} … (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down …")
    finally:
        save_data(httpd.data)

# ---------------------------------------------------------------------------
# Relational SQLite persistence implementation
#
# The functions defined below override the JSON persistence layer entirely.
# They will replace the module-level `load_data` and `save_data` names with
# implementations that read from and write to a normalised SQLite schema.
#
# Note: `_json_load_data` and `_json_save_data` still refer to the original
# JSON functions for seeding default data when the database is empty.

_json_load_data = load_data  # backup original JSON loader
_json_save_data = save_data  # backup original JSON saver

# DB_FILE is already set to BASE_DIR/data.db above; no override needed.

def init_db(conn: sqlite3.Connection) -> None:
    """Initialise SQLite tables for relational persistence."""
    conn.execute("CREATE TABLE IF NOT EXISTS departments (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,
        points INTEGER NOT NULL,
        no_shows INTEGER NOT NULL,
        suspended_until TEXT,
        transactions TEXT,
        department_id INTEGER,
        absences TEXT,
        needs_password_change INTEGER,
        no_show_limit INTEGER,
        -- profile fields
        full_name TEXT,
        student_id TEXT,
        email TEXT,
        agreed_terms INTEGER,
        FOREIGN KEY (department_id) REFERENCES departments(id)
    )""")

    # Ensure new profile columns exist on users table.  SQLite does not
    # support IF NOT EXISTS on ALTER TABLE, so wrap in try/except to
    # ignore errors if the column already exists.  These statements add
    # full_name, student_id, email and agreed_terms columns for the
    # extended profile information.
    for col, col_def in [
        ("full_name", "TEXT"),
        ("student_id", "TEXT"),
        ("email", "TEXT"),
        ("agreed_terms", "INTEGER")
    ]:
        try:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} {col_def}")
        except sqlite3.OperationalError:
            # Column already exists
            pass
    conn.execute("""CREATE TABLE IF NOT EXISTS slots (
        id INTEGER PRIMARY KEY,
        instructor_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        capacity INTEGER NOT NULL,
        type TEXT NOT NULL,
        bookings TEXT,
        -- optional link to a course; can be NULL
        course_id INTEGER,
        -- JSON array of priority student IDs for early booking access
        priority_students TEXT,
        -- ISO timestamp until which priority booking is enforced
        priority_until TEXT,
        FOREIGN KEY (instructor_id) REFERENCES users(id),
        FOREIGN KEY (course_id) REFERENCES courses(id)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY,
        slot_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (slot_id) REFERENCES slots(id),
        FOREIGN KEY (student_id) REFERENCES users(id)
    )""")
    conn.execute("CREATE TABLE IF NOT EXISTS rewards (id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL, cost INTEGER NOT NULL)")
    conn.execute("""CREATE TABLE IF NOT EXISTS redemptions (
        id INTEGER PRIMARY KEY,
        reward_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        redeemed_at TEXT NOT NULL,
        FOREIGN KEY (reward_id) REFERENCES rewards(id),
        FOREIGN KEY (student_id) REFERENCES users(id)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        message TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        is_read INTEGER NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )""")

    # Courses table to store classes taught by instructors.  The students column
    # holds a JSON-encoded array of student IDs.  A course links to its
    # instructor via instructor_id.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            instructor_id INTEGER NOT NULL,
            students TEXT,
            FOREIGN KEY (instructor_id) REFERENCES users(id)
        )
    """)
    # Ensure the new columns exist on the slots table.  SQLite does not
    # support IF NOT EXISTS on ALTER TABLE, so wrap in try/except to
    # gracefully ignore errors if the column already exists.  These
    # statements will add the course_id, priority_students and
    # priority_until columns if they are missing.
    for col, col_def in [
        ("course_id", "INTEGER"),
        ("priority_students", "TEXT"),
        ("priority_until", "TEXT")
    ]:
        try:
            conn.execute(f"ALTER TABLE slots ADD COLUMN {col} {col_def}")
        except sqlite3.OperationalError:
            # Column already exists
            pass
    conn.commit()

def load_data() -> dict:
    """Load persistent state from SQLite, seeding defaults if necessary.

    The project sometimes ships with a richer JSON snapshot than the bundled
    SQLite file.  If SQLite contains users but core portal data such as slots
    and rewards is empty, recover the database from ``data.json`` once so the
    schedule/manage pages reflect the saved state.
    """
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        init_db(conn)
        users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        slots_count = conn.execute("SELECT COUNT(*) FROM slots").fetchone()[0]
        bookings_count = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
        rewards_count = conn.execute("SELECT COUNT(*) FROM rewards").fetchone()[0]
        courses_count = conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
        notifications_count = conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]

        if users_count == 0:
            default_data = _json_load_data()
            save_data(default_data)
        elif all(count == 0 for count in (slots_count, bookings_count, rewards_count, courses_count, notifications_count)):
            default_data = _json_load_data()
            if any(default_data.get(key) for key in ('slots', 'bookings', 'rewards', 'courses', 'notifications')):
                save_data(default_data)

        data = {"next_ids": {}, "departments": [], "users": [], "slots": [], "bookings": [], "rewards": [], "redemptions": [], "notifications": []}
        for row in conn.execute("SELECT id, name FROM departments ORDER BY id"):
            data["departments"].append({"id": row["id"], "name": row["name"]})
        for row in conn.execute(
            "SELECT id, username, password, role, points, no_shows, suspended_until, transactions, department_id, absences, needs_password_change, no_show_limit, full_name, student_id, email, agreed_terms FROM users ORDER BY id"
        ):
            user = {
                "id": row["id"],
                "username": row["username"],
                "password": row["password"],
                "role": row["role"],
                "points": row["points"],
                "no_shows": row["no_shows"],
                "suspended_until": row["suspended_until"],
                "transactions": json.loads(row["transactions"]) if row["transactions"] else [],
                "department_id": row["department_id"],
                "absences": json.loads(row["absences"]) if row["absences"] else {},
                "needs_password_change": bool(row["needs_password_change"]),
                # extended profile fields
                "full_name": row["full_name"],
                "student_id": row["student_id"],
                "email": row["email"],
                "agreed_terms": bool(row["agreed_terms"]) if row["agreed_terms"] is not None else None,
            }
            if row["no_show_limit"] is not None:
                user["no_show_limit"] = row["no_show_limit"]
            data["users"].append(user)
        # Load slots including optional course and priority booking fields
        for row in conn.execute(
            "SELECT id, instructor_id, date, start_time, end_time, capacity, type, bookings, course_id, priority_students, priority_until FROM slots ORDER BY id"
        ):
            data["slots"].append({
                "id": row["id"],
                "instructor_id": row["instructor_id"],
                "date": row["date"],
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "capacity": row["capacity"],
                "type": row["type"],
                # bookings stored as JSON array of booking IDs
                "bookings": json.loads(row["bookings"]) if row["bookings"] else [],
                # optional course identifier
                "course_id": row["course_id"],
                # parse JSON array of priority student IDs
                "priority_students": json.loads(row["priority_students"]) if row["priority_students"] else [],
                # ISO timestamp until which priority booking remains active
                "priority_until": row["priority_until"]
            })
        for row in conn.execute("SELECT id, slot_id, student_id, status, created_at FROM bookings ORDER BY id"):
            data["bookings"].append({
                "id": row["id"],
                "slot_id": row["slot_id"],
                "student_id": row["student_id"],
                "status": row["status"],
                "created_at": row["created_at"]
            })
        for row in conn.execute("SELECT id, name, description, cost FROM rewards ORDER BY id"):
            data["rewards"].append({"id": row["id"], "name": row["name"], "description": row["description"], "cost": row["cost"]})
        for row in conn.execute("SELECT id, reward_id, student_id, redeemed_at FROM redemptions ORDER BY id"):
            data["redemptions"].append({"id": row["id"], "reward_id": row["reward_id"], "student_id": row["student_id"], "redeemed_at": row["redeemed_at"]})
        for row in conn.execute("SELECT id, user_id, message, timestamp, is_read FROM notifications ORDER BY id"):
            data["notifications"].append({"id": row["id"], "user_id": row["user_id"], "message": row["message"], "timestamp": row["timestamp"], "read": bool(row["is_read"])})
        # Load courses from the dedicated table.  The students field is stored as a JSON array
        # of student IDs.  Provide an empty list if no students are set.
        data["courses"] = []
        for row in conn.execute("SELECT id, name, instructor_id, students FROM courses ORDER BY id"):
            data["courses"].append({
                "id": row["id"],
                "name": row["name"],
                "instructor_id": row["instructor_id"],
                "students": json.loads(row["students"]) if row["students"] else []
            })
        for name, table in [
            ("user", "users"),
            ("slot", "slots"),
            ("booking", "bookings"),
            ("reward", "rewards"),
            ("redemption", "redemptions"),
            ("department", "departments"),
            ("notification", "notifications"),
            ("course", "courses")
        ]:
            next_id = conn.execute(f"SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM {table}").fetchone()["next_id"]
            data["next_ids"][name] = next_id
        return data

def save_data(data: dict) -> None:
    """Write in-memory state into the relational SQLite schema."""
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        init_db(conn)
        cur = conn.cursor()
        cur.execute("DELETE FROM notifications")
        cur.execute("DELETE FROM redemptions")
        cur.execute("DELETE FROM bookings")
        cur.execute("DELETE FROM slots")
        cur.execute("DELETE FROM rewards")
        cur.execute("DELETE FROM users")
        cur.execute("DELETE FROM departments")
        # Clear courses before inserting new ones
        cur.execute("DELETE FROM courses")
        # departments
        for dept in data.get("departments", []):
            cur.execute("INSERT INTO departments (id, name) VALUES (?, ?)", (dept["id"], dept["name"]))
        # users
        for user in data.get("users", []):
            trans_json = json.dumps(user.get("transactions", []))
            abs_json = json.dumps(user.get("absences", {}))
            needs_change = 1 if user.get("needs_password_change") else 0
            no_show_limit = user.get("no_show_limit")
            # extended profile fields; default to None if missing
            full_name = user.get("full_name")
            student_id_str = user.get("student_id")
            email = user.get("email")
            agreed_terms = 1 if user.get("agreed_terms") else 0 if user.get("agreed_terms") is not None else None
            cur.execute(
                "INSERT INTO users (id, username, password, role, points, no_shows, suspended_until, transactions, department_id, absences, needs_password_change, no_show_limit, full_name, student_id, email, agreed_terms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    user["id"],
                    user["username"],
                    user["password"],
                    user["role"],
                    user["points"],
                    user["no_shows"],
                    user["suspended_until"],
                    trans_json,
                    user.get("department_id"),
                    abs_json,
                    needs_change,
                    no_show_limit,
                    full_name,
                    student_id_str,
                    email,
                    agreed_terms,
                ),
            )
        # slots
        for slot in data.get("slots", []):
            bookings_json = json.dumps(slot.get("bookings", []))
            # Prepare optional fields.  Use None if missing.
            course_id = slot.get("course_id")
            priority_students_json = json.dumps(slot.get("priority_students", [])) if slot.get("priority_students") is not None else None
            priority_until = slot.get("priority_until")
            cur.execute(
                "INSERT INTO slots (id, instructor_id, date, start_time, end_time, capacity, type, bookings, course_id, priority_students, priority_until) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    slot["id"],
                    slot["instructor_id"],
                    slot["date"],
                    slot["start_time"],
                    slot["end_time"],
                    slot["capacity"],
                    slot["type"],
                    bookings_json,
                    course_id,
                    priority_students_json,
                    priority_until,
                ),
            )
        # bookings
        for booking in data.get("bookings", []):
            cur.execute(
                "INSERT INTO bookings (id, slot_id, student_id, status, created_at) VALUES (?, ?, ?, ?, ?)",
                (booking["id"], booking["slot_id"], booking["student_id"], booking.get("status", "booked"), booking.get("created_at", datetime.utcnow().isoformat()))
            )
        # rewards
        for reward in data.get("rewards", []):
            cur.execute("INSERT INTO rewards (id, name, description, cost) VALUES (?, ?, ?, ?)", (reward["id"], reward["name"], reward["description"], reward["cost"]))
        # redemptions
        for redemption in data.get("redemptions", []):
            cur.execute(
                "INSERT INTO redemptions (id, reward_id, student_id, redeemed_at) VALUES (?, ?, ?, ?)",
                (redemption["id"], redemption["reward_id"], redemption["student_id"], redemption.get("redeemed_at", datetime.utcnow().isoformat()))
            )
        # notifications
        for note in data.get("notifications", []):
            cur.execute(
                "INSERT INTO notifications (id, user_id, message, timestamp, is_read) VALUES (?, ?, ?, ?, ?)",
                (note["id"], note["user_id"], note["message"], note.get("timestamp", datetime.utcnow().isoformat()), 1 if note.get("read") else 0)
            )
        # courses
        for course in data.get("courses", []):
            students_json = json.dumps(course.get("students", []))
            cur.execute(
                "INSERT INTO courses (id, name, instructor_id, students) VALUES (?, ?, ?, ?)",
                (course["id"], course["name"], course["instructor_id"], students_json)
            )
        conn.commit()


if __name__ == '__main__':
    run_server()
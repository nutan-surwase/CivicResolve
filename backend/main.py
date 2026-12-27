from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from collections import defaultdict, deque
from fastapi import Request
import sqlite3, json, re, os, uuid, secrets, hashlib, hmac, time, csv, urllib.request, urllib.parse, threading, logging

logger = logging.getLogger("civicresolve.geocoding")

ROOT = os.path.dirname(__file__)
# Load local environment settings before auth configuration is read.
_env_path = os.path.join(ROOT, ".env")
if os.path.exists(_env_path):
    with open(_env_path, encoding="utf-8", errors="ignore") as _env_file:
        for _line in _env_file:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _key, _value = _line.split("=", 1)
                os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))
DB = os.getenv("CIVICRESOLVE_DB_PATH", os.path.join(ROOT, "grievance.db"))
app = FastAPI(title="CivicResolve AI API", version="1.0.0")
# Keep the existing demo default, but allow deployments to restrict browser origins.
_cors_origins_raw = os.getenv("CIVICRESOLVE_CORS_ORIGINS", "*")
_CORS_ORIGINS = [origin.strip() for origin in _cors_origins_raw.split(",") if origin.strip()]
if not _CORS_ORIGINS:
    _CORS_ORIGINS = ["*"]
app.add_middleware(CORSMiddleware, allow_origins=_CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "X-Requested-With", "Idempotency-Key"])

CATEGORIES = [
    ("WATER", "Water Supply", "Water Department", 3, 0, 0, 1),
    ("ELECTRICITY", "Electricity", "Electricity Department", 2, 0, 0, 1),
    ("SANITATION", "Sanitation & Waste", "Sanitation Department", 2, 0, 0, 1),
    ("ROADS", "Roads & Infrastructure", "Public Works Department", 7, 0, 0, 0),
    ("EDUCATION", "Education", "Education Department", 5, 0, 0, 0),
    ("SAFETY", "Personal Safety / Harassment", "Grievance Redressal Officer", 1, 1, 1, 0),
    ("HEALTH", "Public Health", "Health Department", 2, 0, 0, 0),
    ("OTHER", "Other", "General Grievance Cell", 5, 0, 0, 0),
]
SENSITIVE_TERMS = ["harassment", "threat", "abuse", "assault", "छळ", "धमकी", "मारहाण", "गैरवर्तन", "लैंगिक", "भेदभाव", "blackmail"]

@contextmanager
def db():
    """Yield a transaction-scoped SQLite connection and always close it."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS grievances(
            id TEXT PRIMARY KEY, name TEXT, language TEXT, category_id TEXT, category TEXT,
            description TEXT, location TEXT, urgency TEXT, status TEXT, department TEXT,
            sensitive INTEGER, duplicate_group TEXT, created_at TEXT, due_at TEXT,
            confidence REAL, resolution TEXT, disputed INTEGER DEFAULT 0,
            assigned_to TEXT, latitude REAL, longitude REAL)""")
        grievance_columns = {row["name"] for row in c.execute("PRAGMA table_info(grievances)").fetchall()}
        if "assigned_to" not in grievance_columns:
            c.execute("ALTER TABLE grievances ADD COLUMN assigned_to TEXT")
        if "latitude" not in grievance_columns:
            c.execute("ALTER TABLE grievances ADD COLUMN latitude REAL")
        if "longitude" not in grievance_columns:
            c.execute("ALTER TABLE grievances ADD COLUMN longitude REAL")
        c.execute("""CREATE TABLE IF NOT EXISTS audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT, grievance_id TEXT, actor TEXT, model TEXT,
            confidence REAL, timestamp TEXT, action TEXT, reasoning TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS geocode_cache(
            cache_key TEXT PRIMARY KEY, response_json TEXT NOT NULL, cached_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS managed_officers(
            officer_id TEXT PRIMARY KEY, department TEXT NOT NULL, display_name TEXT NOT NULL,
            availability TEXT NOT NULL DEFAULT 'AVAILABLE', max_open_cases INTEGER NOT NULL DEFAULT 20,
            is_demo INTEGER NOT NULL DEFAULT 1, verification_status TEXT NOT NULL DEFAULT 'DEMO', verification_reference TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS auth_sessions(
            token_hash TEXT PRIMARY KEY, session_json TEXT NOT NULL,
            expires_at REAL NOT NULL, created_at REAL NOT NULL,
            last_seen_at REAL NOT NULL)""")
        managed_columns = {r['name'] for r in c.execute('PRAGMA table_info(managed_officers)').fetchall()}
        if 'verification_status' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'DEMO'")
        if 'verification_reference' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN verification_reference TEXT DEFAULT ''")
        if 'department_id' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN department_id TEXT DEFAULT ''")
        if 'taluka_id' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN taluka_id TEXT DEFAULT ''")
        if 'taluka_name' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN taluka_name TEXT DEFAULT ''")
        if 'password_hash' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN password_hash TEXT DEFAULT ''")
        if 'must_change_password' not in managed_columns: c.execute("ALTER TABLE managed_officers ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 1")
        c.execute("CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry ON auth_sessions(expires_at)")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
            phone TEXT NOT NULL UNIQUE, email_verified INTEGER DEFAULT 1, phone_verified INTEGER DEFAULT 0,
            created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_pending_registration(
            email TEXT NOT NULL, phone TEXT NOT NULL, full_name TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(email,phone))""")
        c.execute("""CREATE TABLE IF NOT EXISTS supervisor_users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE, email_verified INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS supervisor_pending_registration(
            email TEXT PRIMARY KEY, full_name TEXT NOT NULL, created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_otps(
            id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, phone TEXT NOT NULL,
            otp_hash TEXT NOT NULL, purpose TEXT NOT NULL, expires_at REAL NOT NULL,
            attempts INTEGER DEFAULT 0, created_at REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_grievance_links(
            grievance_id TEXT PRIMARY KEY, citizen_id INTEGER NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS grievance_idempotency(
            scope TEXT NOT NULL, idempotency_key TEXT NOT NULL, payload_hash TEXT NOT NULL,
            response_json TEXT, created_at TEXT NOT NULL, grievance_id TEXT,
            PRIMARY KEY(scope,idempotency_key))""")
        idem_columns = {r["name"] for r in c.execute("PRAGMA table_info(grievance_idempotency)").fetchall()}
        if "grievance_id" not in idem_columns:
            c.execute("ALTER TABLE grievance_idempotency ADD COLUMN grievance_id TEXT")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_status_seen(
            grievance_id TEXT PRIMARY KEY, last_status TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT, citizen_id INTEGER NOT NULL, grievance_id TEXT NOT NULL,
            message TEXT NOT NULL, created_at TEXT NOT NULL, is_read INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS notification_outbox(
            id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT NOT NULL UNIQUE, grievance_id TEXT NOT NULL,
            citizen_id INTEGER NOT NULL, channel TEXT NOT NULL, recipient TEXT NOT NULL, recipient_name TEXT,
            subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 5,
            next_attempt_at REAL NOT NULL, last_error TEXT, created_at TEXT NOT NULL, sent_at TEXT,
            lease_until REAL, lease_token TEXT)""")
        outbox_columns = {r["name"] for r in c.execute("PRAGMA table_info(notification_outbox)").fetchall()}
        if "lease_until" not in outbox_columns: c.execute("ALTER TABLE notification_outbox ADD COLUMN lease_until REAL")
        if "lease_token" not in outbox_columns: c.execute("ALTER TABLE notification_outbox ADD COLUMN lease_token TEXT")
        count = c.execute("SELECT COUNT(*) n FROM grievances").fetchone()["n"]
        if count == 0:
            samples = [
                ("Water supply stopped in Ward 5 for three days", "Ward 5", "WATER", "High"),
                ("No drinking water in our locality", "Ward 5", "WATER", "High"),
                ("Street lights are not working near the bus stand", "Central Bus Stand", "ELECTRICITY", "Medium"),
                ("Garbage has not been collected for a week", "Market Road", "SANITATION", "Medium"),
                ("Road has a large pothole near school", "School Road", "ROADS", "Medium"),
            ]
            for desc, loc, cat, urg in samples:
                add_grievance(c, "Demo Citizen", "English", cat, desc, loc, urg, seed=True)

def add_grievance(c, name, language, cat_id, desc, location, urgency, seed=False):
    cat = next((x for x in CATEGORIES if x[0] == cat_id), CATEGORIES[-1])
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    gid = "CR-" + uuid.uuid4().hex[:8].upper()
    sensitive = int(cat[4] or any(t in desc.lower() for t in SENSITIVE_TERMS))
    # Similarity matching uses normalized meaningful words and same broad location.
    words = set(re.findall(r"[a-zA-Z]{3,}|[\u0900-\u097F]{2,}", desc.lower()))
    dup = None
    for row in c.execute("SELECT id, description, location, duplicate_group FROM grievances").fetchall():
        old = set(re.findall(r"[a-zA-Z]{3,}|[\u0900-\u097F]{2,}", row["description"].lower()))
        union = words | old
        sim = len(words & old) / max(1, len(union))
        same_loc = location and row["location"] and location.lower() in row["location"].lower() or row["location"].lower() in location.lower()
        if sim >= 0.35 and same_loc:
            dup = row["duplicate_group"] or row["id"]
            c.execute("UPDATE grievances SET duplicate_group=? WHERE id=?", (dup, row["id"]))
            break
    status = "Human Review" if sensitive else "Assigned"
    due = now + timedelta(days=cat[3])
    c.execute("""INSERT INTO grievances(
        id,name,language,category_id,category,description,location,urgency,status,department,
        sensitive,duplicate_group,created_at,due_at,confidence,resolution,disputed,assigned_to
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (gid, name, language, cat_id, cat[1], desc, location, urgency, status, cat[2], sensitive, dup, now.isoformat(), due.isoformat(), 0.91, "", 0, None))
    audit(c, gid, "AI_SYSTEM", "rule-engine+demo-llm", 0.91, "INTAKE_CLASSIFIED", f"Category={cat[1]}; department={cat[2]}; sensitive={bool(sensitive)}; human review gate applied.")
    if dup:
        audit(c, gid, "AI_SYSTEM", "duplicate-matcher", 0.86, "DUPLICATE_GROUPED", f"Possible related incident group {dup}; individual ticket retained.")
    if not seed:
        audit(c, gid, "AI_SYSTEM", "workflow-engine", 0.93, "ROUTED", "Mock assignment created; no external notification was sent.")
    return gid

def audit(c, gid, actor, model, confidence, action, reasoning):
    c.execute("INSERT INTO audit(grievance_id,actor,model,confidence,timestamp,action,reasoning) VALUES(?,?,?,?,?,?,?)",
              (gid, actor, model, confidence, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), action, reasoning))

init_db()

# Persistent session store. The raw bearer token is never written to the database;
# only its SHA-256 digest is stored. All app workers sharing CIVICRESOLVE_DB_PATH
# can resolve the same session after a restart or across processes.
AUTH_SESSIONS = {}  # compatibility cache for older tests and local demo helpers
SESSION_TTL = max(60, int(os.getenv("SESSION_TTL_SECONDS", "28800")))
_AUTH_SESSION_MAX_KEYS = max(100, int(os.getenv("AUTH_SESSION_MAX_KEYS", "10000")))
_AUTH_SESSION_SWEEP_INTERVAL = 128
_AUTH_SESSION_REQUESTS = 0

def _session_token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def _session_redis_client():
    redis_url = os.getenv("SESSION_REDIS_URL", "").strip()
    if not redis_url:
        return None
    try:
        import redis
        client = redis.Redis.from_url(redis_url, decode_responses=True,
                                      socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        return client
    except Exception as exc:
        raise RuntimeError("Shared session Redis is configured but unavailable.") from exc

def _prune_auth_sessions(now=None):
    """Prune expired compatibility-cache entries and persistent sessions."""
    current = time.time() if now is None else float(now)
    for token, record in list(AUTH_SESSIONS.items()):
        try:
            expired = float(record.get("expires", 0)) <= current
        except (TypeError, ValueError):
            expired = True
        if expired:
            AUTH_SESSIONS.pop(token, None)
    while len(AUTH_SESSIONS) > _AUTH_SESSION_MAX_KEYS:
        AUTH_SESSIONS.pop(next(iter(AUTH_SESSIONS)), None)
    # Persistent cleanup is deliberately batched; lookup also rejects expired rows.
    try:
        with db() as c:
            c.execute("DELETE FROM auth_sessions WHERE expires_at<=?", (current,))
    except sqlite3.Error:
        # init_db may not have run yet during module startup or isolated tests.
        pass

def _store_auth_session(token, record):
    _prune_auth_sessions()
    expires = float(record.get("expires", time.time() + SESSION_TTL))
    now = time.time()
    serialized = json.dumps(record, separators=(",", ":"))
    redis_client = _session_redis_client()
    if redis_client is not None:
        redis_client.setex("civicresolve:session:" + _session_token_hash(token),
                           max(1, int(expires - now)), serialized)
    else:
        with db() as c:
            c.execute("""INSERT INTO auth_sessions(token_hash,session_json,expires_at,created_at,last_seen_at)
                         VALUES(?,?,?,?,?) ON CONFLICT(token_hash) DO UPDATE SET
                         session_json=excluded.session_json, expires_at=excluded.expires_at,
                         last_seen_at=excluded.last_seen_at""",
                      (_session_token_hash(token), serialized, expires, now, now))
    AUTH_SESSIONS[token] = record
    _prune_auth_sessions()

def _delete_auth_session(token):
    if not token:
        return
    AUTH_SESSIONS.pop(token, None)
    redis_client = _session_redis_client()
    if redis_client is not None:
        redis_client.delete("civicresolve:session:" + _session_token_hash(token))
    else:
        with db() as c:
            c.execute("DELETE FROM auth_sessions WHERE token_hash=?", (_session_token_hash(token),))

DEMO_CITIZEN_ID = os.getenv("DEMO_CITIZEN_ID", "citizen@demo.gov")
DEMO_CITIZEN_PASSWORD = os.getenv("DEMO_CITIZEN_PASSWORD", "Citizen@123")
DEMO_OFFICER_ID = os.getenv("DEMO_OFFICER_ID", "officer@demo.gov")
DEMO_OFFICER_PASSWORD = os.getenv("DEMO_OFFICER_PASSWORD", "Officer@123")
DEMO_OFFICER_DEPARTMENT = os.getenv("DEMO_OFFICER_DEPARTMENT", "Water Department")
DEMO_SUPERVISOR_ID = os.getenv("DEMO_SUPERVISOR_ID", "supervisor@demo.gov")
DEMO_SUPERVISOR_PASSWORD = os.getenv("DEMO_SUPERVISOR_PASSWORD", "Supervisor@123")
DEPARTMENTS = [
    "Public Works Department", "Water Supply Department", "Sanitation Department",
    "Public Health Department", "Electricity Distribution Department", "Revenue Department",
    "Rural Development Department", "Municipal Administration", "Women and Child Development Department",
    "Social Justice Department", "Education Department", "Transport Department",
    "Agriculture Department", "Animal Husbandry Department", "Food and Civil Supplies Department",
    "Police / Public Safety Liaison", "District Women Support Cell", "District Child Protection Unit",
    "Disaster Management Cell", "District Grievance Coordination Cell",
    # Legacy department labels remain accepted for old demo accounts and saved records.
    "Water Department", "Electricity Department", "Health Department",
    "Grievance Redressal Officer", "General Grievance Cell",
]
# The shared demo account can select a department scope. In deployed environments,
# restrict this list or use DEMO_OFFICER_ACCOUNTS_JSON for one-department accounts.
DEMO_OFFICER_ALLOWED_DEPARTMENTS = os.getenv("DEMO_OFFICER_ALLOWED_DEPARTMENTS", ",".join(DEPARTMENTS))

_AUTH_RATE_BUCKETS = defaultdict(deque)
_AUTH_RATE_BUCKET_MAX_KEYS = 4096
_AUTH_RATE_BUCKET_SWEEP_INTERVAL = 256
_AUTH_RATE_BUCKET_REQUESTS = 0

def _prune_auth_rate_buckets(now=None):
    """Bound per-IP limiter memory and discard buckets outside the longest OTP window."""
    global _AUTH_RATE_BUCKET_REQUESTS
    current = time.monotonic() if now is None else now
    stale_before = current - 600
    for key, hits in list(_AUTH_RATE_BUCKETS.items()):
        while hits and hits[0] < stale_before:
            hits.popleft()
        if not hits:
            _AUTH_RATE_BUCKETS.pop(key, None)
    while len(_AUTH_RATE_BUCKETS) > _AUTH_RATE_BUCKET_MAX_KEYS:
        oldest_key = min(_AUTH_RATE_BUCKETS, key=lambda key: _AUTH_RATE_BUCKETS[key][-1])
        _AUTH_RATE_BUCKETS.pop(oldest_key, None)

def _rate_limit_dependency(scope, limit, window_seconds):
    def dependency(request: Request):
        global _AUTH_RATE_BUCKET_REQUESTS
        client_ip = request.client.host if request.client else "unknown"
        key = (scope, client_ip)
        current = time.monotonic()
        _AUTH_RATE_BUCKET_REQUESTS += 1
        if (_AUTH_RATE_BUCKET_REQUESTS % _AUTH_RATE_BUCKET_SWEEP_INTERVAL == 0
                or len(_AUTH_RATE_BUCKETS) >= _AUTH_RATE_BUCKET_MAX_KEYS):
            _prune_auth_rate_buckets(current)
        hits = _AUTH_RATE_BUCKETS[key]
        while hits and current - hits[0] > window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, "Too many authentication requests. Please wait and try again.")
        hits.append(current)
    return dependency

AUTH_LOGIN_LIMIT = _rate_limit_dependency("login", 30, 60)
OTP_REQUEST_LIMIT = _rate_limit_dependency("otp-request", 5, 600)
OTP_VERIFY_LIMIT = _rate_limit_dependency("otp-verify", 30, 60)

class LoginIn(BaseModel):
    role: str = Field(pattern=r"^(citizen|officer|supervisor)$")
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    department: str = Field(default="", max_length=128)
    anonymous: bool = False

class CitizenRegisterStart(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(min_length=10, max_length=20)

class CitizenOtpVerify(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(min_length=10, max_length=20)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: str = "register"

class SupervisorRegisterStart(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=254)

class SupervisorOtpStart(BaseModel):
    email: str = Field(min_length=5, max_length=254)

class SupervisorOtpVerify(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

def resolve_session(authorization: str = ""):
    global _AUTH_SESSION_REQUESTS
    token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not token:
        return None
    _AUTH_SESSION_REQUESTS += 1
    if _AUTH_SESSION_REQUESTS % _AUTH_SESSION_SWEEP_INTERVAL == 0:
        _prune_auth_sessions()
    now = datetime.now(timezone.utc).timestamp()
    record = None
    try:
        redis_client = _session_redis_client()
        if redis_client is not None:
            raw = redis_client.get("civicresolve:session:" + _session_token_hash(token))
            record = json.loads(raw) if raw else None
        else:
            with db() as c:
                row = c.execute("SELECT session_json,expires_at FROM auth_sessions WHERE token_hash=?",
                                (_session_token_hash(token),)).fetchone()
                if row:
                    if float(row["expires_at"]) <= now:
                        c.execute("DELETE FROM auth_sessions WHERE token_hash=?", (_session_token_hash(token),))
                    else:
                        record = json.loads(row["session_json"])
                        c.execute("UPDATE auth_sessions SET last_seen_at=? WHERE token_hash=?",
                                  (now, _session_token_hash(token)))
    except (sqlite3.Error, ValueError, TypeError, json.JSONDecodeError, RuntimeError):
        # If shared Redis is configured but unavailable, do not accept a process-local
        # cache entry: that would make authentication differ between workers.
        if os.getenv("SESSION_REDIS_URL", "").strip():
            return None
        record = None
    # Compatibility fallback supports existing unit tests that inject sessions directly.
    if record is None and not os.getenv("SESSION_REDIS_URL", "").strip():
        record = AUTH_SESSIONS.get(token)
    if not record:
        return None
    try:
        expired = float(record.get("expires", 0)) <= now
    except (TypeError, ValueError):
        expired = True
    if expired:
        AUTH_SESSIONS.pop(token, None)
        try:
            redis_client = _session_redis_client()
            if redis_client is not None:
                redis_client.delete("civicresolve:session:" + _session_token_hash(token))
            else:
                with db() as c:
                    c.execute("DELETE FROM auth_sessions WHERE token_hash=?", (_session_token_hash(token),))
        except Exception:
            pass
        return None
    return record

def require_role(role):
    def dependency(authorization: str = Header(default="")):
        session = resolve_session(authorization)
        if not session:
            raise HTTPException(401, "Please log in to continue.")
        if session["role"] != role:
            raise HTTPException(403, f"{role.title()} access required.")
        return session
    return dependency

def require_staff(authorization: str = Header(default="")):
    session = resolve_session(authorization)
    if not session:
        raise HTTPException(401, "Please log in to continue.")
    if session.get("role") not in ("officer", "supervisor"):
        raise HTTPException(403, "Department staff access required.")
    return session

def staff_can_access_department(session, department):
    return bool(session and (session.get("role") == "supervisor" or session.get("department") == department))

def staff_can_access_grievance(session, grievance):
    if not staff_can_access_department(session, grievance.get("department") if isinstance(grievance, dict) else grievance["department"]):
        return False
    if session.get("role") != "officer" or not session.get("taluka"):
        return True
    location = grievance.get("location", "") if isinstance(grievance, dict) else grievance["location"]
    return session["taluka"].strip().casefold() in str(location or "").casefold()

def _officer_department_for_credentials(identifier, password, requested_department=""):
    """Authenticate an officer and return the department scope they are authorized to view."""
    if hmac.compare_digest(identifier.lower(), DEMO_OFFICER_ID.lower()) and hmac.compare_digest(password, DEMO_OFFICER_PASSWORD):
        allowed = {x.strip() for x in DEMO_OFFICER_ALLOWED_DEPARTMENTS.split(",") if x.strip()} & set(DEPARTMENTS)
        selected = requested_department.strip() or DEMO_OFFICER_DEPARTMENT
        return selected if selected in allowed else None
    raw = os.getenv("DEMO_OFFICER_ACCOUNTS_JSON", "{}").strip() or "{}"
    try:
        accounts = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(accounts, dict):
        return None
    for account_id, details in accounts.items():
        if not isinstance(details, dict) or not isinstance(details.get("password"), str) or len(details["password"]) < 12:
            continue
        if hmac.compare_digest(str(account_id).lower(), identifier.lower()) and hmac.compare_digest(details["password"], password):
            department = details.get("department", "")
            if requested_department and requested_department.strip() != department:
                return None
            return department if department in DEPARTMENTS else None
    return None

def _hash_officer_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 240000).hex()
    return f"pbkdf2_sha256$240000${salt}${digest}"

def _verify_officer_password(password, encoded):
    try:
        algorithm, rounds, salt, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256": return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

def _managed_officer_for_login(identifier, password, requested_department=""):
    with db() as c:
        rows = c.execute("SELECT * FROM managed_officers WHERE lower(officer_id)=lower(?)", (identifier,)).fetchall()
        for row in rows:
            if not row["password_hash"] or not _verify_officer_password(password, row["password_hash"]):
                continue
            if requested_department and requested_department.strip() != row["department"]:
                return None
            return row
    return None

def _otp_hash(email, phone, otp):
    return hashlib.sha256(f"{email.lower()}|{phone}|{otp}|{os.getenv('CIVICRESOLVE_OTP_PEPPER','local-civicresolve-otp')}".encode()).hexdigest()

def _provider_settings():
    return {
        "brevo_key": os.getenv("BREVO_API_KEY", "").strip(),
        "brevo_sender": os.getenv("BREVO_SENDER_EMAIL", "").strip(),
        "brevo_name": os.getenv("BREVO_SENDER_NAME", "CivicResolve").strip() or "CivicResolve",
    }

def _send_email(to_email, to_name, subject, text_body):
    cfg = _provider_settings()
    if not (cfg["brevo_key"] and cfg["brevo_sender"]):
        return False, "email_not_configured"
    import httpx
    payload = {
        "sender": {"name": cfg["brevo_name"], "email": cfg["brevo_sender"]},
        "to": [{"email": to_email, "name": to_name or "Citizen"}],
        "subject": subject,
        "textContent": text_body,
    }
    try:
        response = httpx.post("https://api.brevo.com/v3/smtp/email",
            headers={"accept":"application/json","api-key":cfg["brevo_key"],"content-type":"application/json"},
            json=payload, timeout=15.0)
        if response.status_code in (200, 201, 202):
            return True, "sent"
        return False, f"provider_error_{response.status_code}"
    except Exception:
        return False, "provider_unavailable"

def _send_otp_to_available_channels(email, phone, full_name, otp):
    """Email-only verification. Phone is retained as profile/contact data, not verified."""
    cfg = _provider_settings()
    if not (cfg["brevo_key"] and cfg["brevo_sender"]):
        raise HTTPException(503, "Email OTP is not configured. Configure BREVO_API_KEY and BREVO_SENDER_EMAIL.")
    ok, state = _send_email(email, full_name, "Your CivicResolve verification code",
        f"Hello {full_name or 'Citizen'},\n\nYour CivicResolve verification code is {otp}. It expires in 5 minutes. Do not share this code.")
    if not ok:
        raise HTTPException(502, "Email OTP could not be delivered. Check Brevo credentials and verified sender.")
    return ["email"]

def process_notification_outbox(limit=20):
    """Deliver durable email notifications; failed attempts are retried with backoff."""
    cfg = _provider_settings()
    if not (cfg["brevo_key"] and cfg["brevo_sender"]):
        return {"sent": 0, "retrying": 0, "failed": 0, "waiting_for_config": True}
    now_ts = datetime.now(timezone.utc).timestamp()
    lease_token = uuid.uuid4().hex
    with db() as c:
        # Serialize claims across worker processes before selecting eligible rows.
        c.execute("BEGIN IMMEDIATE")
        rows = c.execute("SELECT id FROM notification_outbox WHERE (status IN ('pending','retry') AND next_attempt_at<=?) OR (status='processing' AND COALESCE(lease_until,0)<=?) ORDER BY id LIMIT ?",
                         (now_ts, now_ts, max(1, min(int(limit), 100)))).fetchall()
        for candidate in rows:
            c.execute("UPDATE notification_outbox SET status='processing',lease_until=?,lease_token=? WHERE id=? AND ((status IN ('pending','retry') AND next_attempt_at<=?) OR (status='processing' AND COALESCE(lease_until,0)<=?))",
                      (now_ts + 90, lease_token, candidate['id'], now_ts, now_ts))
        claimed = c.execute("SELECT * FROM notification_outbox WHERE lease_token=? AND status='processing' ORDER BY id", (lease_token,)).fetchall()
    counts = {"sent": 0, "retrying": 0, "failed": 0, "waiting_for_config": False}
    for row in claimed:
        try:
            ok, detail = _send_email(row["recipient"], row["recipient_name"] or "Citizen", row["subject"], row["body"])
        except Exception as exc:
            # Provider exceptions can contain recipient addresses, request URLs, or credentials.
            ok, detail = False, f"delivery_error_{type(exc).__name__}"
        with db() as c:
            current = c.execute("SELECT attempts,max_attempts,status FROM notification_outbox WHERE id=? AND lease_token=?", (row["id"], lease_token)).fetchone()
            if not current or current["status"] != 'processing':
                continue
            attempts = int(current["attempts"]) + 1
            if ok:
                c.execute("UPDATE notification_outbox SET status='sent',attempts=?,last_error=NULL,sent_at=?,lease_until=NULL,lease_token=NULL WHERE id=? AND lease_token=?",
                          (attempts, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), row["id"], lease_token))
                counts["sent"] += 1
            elif attempts >= int(current["max_attempts"]):
                c.execute("UPDATE notification_outbox SET status='failed',attempts=?,last_error=?,next_attempt_at=0,lease_until=NULL,lease_token=NULL WHERE id=? AND lease_token=?",
                          (attempts, detail[:200], row["id"], lease_token))
                counts["failed"] += 1
            else:
                delay = min(60 * (2 ** (attempts - 1)), 3600)
                c.execute("UPDATE notification_outbox SET status='retry',attempts=?,last_error=?,next_attempt_at=?,lease_until=NULL,lease_token=NULL WHERE id=? AND lease_token=?",
                          (attempts, detail[:200], now_ts + delay, row["id"], lease_token))
                counts["retrying"] += 1
    return counts


def _send_status_notification(citizen, grievance_id, status, department):
    """Queue status email once per in-app status event, then attempt immediate delivery."""
    citizen = dict(citizen) if citizen is not None else {}
    if not citizen.get("email") or not citizen.get("email_verified", 1):
        return []
    with db() as c:
        event = c.execute("SELECT id FROM citizen_notifications WHERE grievance_id=? ORDER BY id DESC LIMIT 1", (grievance_id,)).fetchone()
        event_key = f"status:{grievance_id}:{event['id'] if event else uuid.uuid4().hex}"
        if status == "Submitted":
            subject = f"Your CivicResolve grievance was submitted: {grievance_id}"
            message = (f"Hello {citizen.get('full_name') or 'Citizen'},\n\n"
                       f"Your grievance has been successfully submitted.\n"
                       f"Complaint ID: {grievance_id}\n"
                       f"Current status: {status}\n"
                       f"Department: {department or 'Not assigned'}\n\n"
                       "You can sign in to CivicResolve at any time to track your grievance. "
                       "We will email you when its status changes.")
        else:
            subject = f"CivicResolve complaint update: {grievance_id}"
            message = (f"Hello {citizen.get('full_name') or 'Citizen'},\n\n"
                       f"Your grievance {grievance_id} has a status update.\n"
                       f"Current status: {status}\n"
                       f"Department: {department or 'Not assigned'}\n\n"
                       "Sign in to CivicResolve to view the latest tracking details.")
        c.execute("""INSERT OR IGNORE INTO notification_outbox
            (event_key,grievance_id,citizen_id,channel,recipient,recipient_name,subject,body,status,attempts,max_attempts,next_attempt_at,created_at)
            VALUES(?,?,?,?,?,?,?,?,'pending',0,5,?,?)""",
            (event_key, grievance_id, int(citizen.get("id", 0)), "email", citizen["email"], citizen.get("full_name", "Citizen"),
             subject, message, datetime.now(timezone.utc).timestamp(),
             datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    result = process_notification_outbox(limit=10)
    return ["email"] if result["sent"] else []

def _issue_otp(email, phone, purpose, full_name="Citizen"):
    email=email.strip().lower(); phone=re.sub(r"[^0-9+]", "", phone)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    if not re.fullmatch(r"\+?[0-9]{10,15}", phone):
        raise HTTPException(400, "Enter a valid phone number with country code if needed.")
    now=datetime.now(timezone.utc).timestamp()
    otp=f"{secrets.randbelow(1000000):06d}"
    with db() as c:
        recent=c.execute("SELECT COUNT(*) n FROM citizen_otps WHERE (email=? OR phone=?) AND created_at>?",(email,phone,now-600)).fetchone()["n"]
        if recent>=5: raise HTTPException(429,"Too many OTP requests. Try again after 10 minutes.")
        c.execute("DELETE FROM citizen_otps WHERE email=? OR phone=?",(email,phone))
        c.execute("INSERT INTO citizen_otps(email,phone,otp_hash,purpose,expires_at,attempts,created_at) VALUES(?,?,?,?,?,?,?)",
                  (email,phone,_otp_hash(email,phone,otp),purpose,now+300,0,now))
    try:
        delivered = _send_otp_to_available_channels(email, phone, full_name, otp)
    except Exception:
        with db() as c:
            c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=? AND purpose=? AND created_at=?", (email,phone,purpose,now))
        raise
    return {"ok":True,"delivery_mode":"external","delivered_to":delivered,
            "message":"Verification code sent to your email address. It expires in 5 minutes."}

@app.post("/api/auth/citizen/register/start", dependencies=[Depends(OTP_REQUEST_LIMIT)])
def citizen_register_start(payload: CitizenRegisterStart):
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone)
    with db() as c:
        exists=c.execute("SELECT id FROM citizen_users WHERE lower(email)=? OR phone=?",(email,phone)).fetchone()
        if exists: raise HTTPException(409,"An account already exists with this email or phone number.")
        pending = c.execute("SELECT email,phone FROM citizen_pending_registration WHERE lower(email)=? OR phone=?", (email,phone)).fetchone()
        if pending and (pending["email"].lower() != email or pending["phone"] != phone):
            raise HTTPException(409,"A pending registration already uses this email or phone. Continue that registration or wait for it to expire.")
    with db() as c:
        c.execute("INSERT OR REPLACE INTO citizen_pending_registration(email,phone,full_name,created_at) VALUES(?,?,?,?)",(email,phone,payload.full_name.strip(),datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    try:
        result=_issue_otp(email,phone,"register",payload.full_name.strip())
    except Exception:
        with db() as c:
            c.execute("DELETE FROM citizen_pending_registration WHERE email=? AND phone=?", (email,phone))
        raise
    result["full_name"]=payload.full_name.strip()
    return result

@app.post("/api/auth/citizen/verify-registration", dependencies=[Depends(OTP_VERIFY_LIMIT)])
def citizen_verify_registration(payload: CitizenOtpVerify):
    # The full name is stored with the pending challenge in the companion table.
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone); now=datetime.now(timezone.utc).timestamp()
    incorrect_otp = False
    with db() as c:
        challenge=c.execute("SELECT * FROM citizen_otps WHERE email=? AND phone=? AND purpose='register' ORDER BY id DESC LIMIT 1",(email,phone)).fetchone()
        if not challenge or challenge["expires_at"]<now: raise HTTPException(400,"OTP expired. Request a new OTP.")
        if challenge["attempts"]>=5: raise HTTPException(429,"OTP attempts exceeded. Request a new OTP.")
        if not hmac.compare_digest(challenge["otp_hash"],_otp_hash(email,phone,payload.otp.strip())):
            c.execute("UPDATE citizen_otps SET attempts=attempts+1 WHERE id=?",(challenge["id"],))
            incorrect_otp = True
        else:
            pending=c.execute("SELECT full_name FROM citizen_pending_registration WHERE email=? AND phone=?",(email,phone)).fetchone()
            if not pending: raise HTTPException(400,"Registration session not found. Start again.")
            c.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",(pending["full_name"],email,phone,1,0,datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
            citizen_id=c.execute("SELECT id FROM citizen_users WHERE email=?",(email,)).fetchone()["id"]
            c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=?",(email,phone)); c.execute("DELETE FROM citizen_pending_registration WHERE email=? AND phone=?",(email,phone))
    if incorrect_otp:
        raise HTTPException(400,"Incorrect OTP. Please try again.")
    token=secrets.token_urlsafe(36); _store_auth_session(token,{"role":"citizen","identifier":email,"department":"","anonymous":False,"citizen_id":citizen_id,"full_name":pending["full_name"],"expires":datetime.now(timezone.utc).timestamp()+SESSION_TTL})
    return {"access_token":token,"token_type":"bearer","role":"citizen","anonymous":False,"user":{"identifier":email,"full_name":pending["full_name"],"role":"citizen"}}

@app.post("/api/auth/citizen/otp-login/start", dependencies=[Depends(OTP_REQUEST_LIMIT)])
def citizen_otp_login_start(payload: CitizenRegisterStart):
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone)
    with db() as c:
        row=c.execute("SELECT id FROM citizen_users WHERE email=? AND phone=?",(email,phone)).fetchone()
        if not row: raise HTTPException(404,"No Citizen account found for this email and phone.")
    return _issue_otp(email,phone,"login", "Citizen")

@app.post("/api/auth/citizen/otp-login/verify", dependencies=[Depends(OTP_VERIFY_LIMIT)])
def citizen_otp_login_verify(payload: CitizenOtpVerify):
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone); now=datetime.now(timezone.utc).timestamp()
    incorrect_otp = False
    with db() as c:
        challenge=c.execute("SELECT * FROM citizen_otps WHERE email=? AND phone=? AND purpose='login' ORDER BY id DESC LIMIT 1",(email,phone)).fetchone()
        user=c.execute("SELECT * FROM citizen_users WHERE email=? AND phone=?",(email,phone)).fetchone()
        if not challenge or challenge["expires_at"]<now or not user: raise HTTPException(400,"OTP expired or account not found.")
        if challenge["attempts"]>=5: raise HTTPException(429,"OTP attempts exceeded.")
        if not hmac.compare_digest(challenge["otp_hash"],_otp_hash(email,phone,payload.otp.strip())):
            c.execute("UPDATE citizen_otps SET attempts=attempts+1 WHERE id=?",(challenge["id"],))
            incorrect_otp = True
        else:
            c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=?",(email,phone))
    if incorrect_otp:
        raise HTTPException(400,"Incorrect OTP.")
    token=secrets.token_urlsafe(36); _store_auth_session(token,{"role":"citizen","identifier":email,"department":"","anonymous":False,"citizen_id":user["id"],"full_name":user["full_name"],"expires":now+SESSION_TTL})
    return {"access_token":token,"token_type":"bearer","role":"citizen","anonymous":False,"user":{"identifier":email,"full_name":user["full_name"],"role":"citizen"}}

def _supervisor_issue_otp(email, purpose, full_name="Supervisor"):
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    marker = "SUPERVISOR"
    now = datetime.now(timezone.utc).timestamp()
    otp = f"{secrets.randbelow(1000000):06d}"
    with db() as c:
        recent = c.execute("SELECT COUNT(*) n FROM citizen_otps WHERE email=? AND purpose LIKE 'supervisor_%' AND created_at>?", (email, now-600)).fetchone()["n"]
        if recent >= 5:
            raise HTTPException(429, "Too many OTP requests. Try again after 10 minutes.")
        c.execute("DELETE FROM citizen_otps WHERE email=? AND purpose LIKE 'supervisor_%'", (email,))
        c.execute("INSERT INTO citizen_otps(email,phone,otp_hash,purpose,expires_at,attempts,created_at) VALUES(?,?,?,?,?,?,?)",
                  (email, marker, _otp_hash(email, marker, otp), purpose, now+300, 0, now))
    try:
        _send_otp_to_available_channels(email, marker, full_name, otp)
    except Exception:
        with db() as c:
            c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=? AND purpose=? AND created_at=?", (email, marker, purpose, now))
        raise
    return {"ok": True, "delivery_mode": "external", "message": "Supervisor verification code sent to the registered email. It expires in 5 minutes."}

@app.post("/api/auth/supervisor/register/start", dependencies=[Depends(OTP_REQUEST_LIMIT)])
def supervisor_register_start(payload: SupervisorRegisterStart):
    email = payload.email.strip().lower()
    name = payload.full_name.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    with db() as c:
        count = c.execute("SELECT COUNT(*) n FROM supervisor_users").fetchone()["n"]
        if count:
            raise HTTPException(409, "A Supervisor account is already registered. Use Already registered? Login with OTP.")
        if c.execute("SELECT 1 FROM supervisor_pending_registration WHERE email=?", (email,)).fetchone() is None:
            c.execute("DELETE FROM supervisor_pending_registration")
        c.execute("INSERT OR REPLACE INTO supervisor_pending_registration(email,full_name,created_at) VALUES(?,?,?)", (email, name, datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    try:
        return _supervisor_issue_otp(email, "supervisor_register", name)
    except Exception:
        with db() as c:
            c.execute("DELETE FROM supervisor_pending_registration WHERE email=?", (email,))
        raise

@app.post("/api/auth/supervisor/register/verify", dependencies=[Depends(OTP_VERIFY_LIMIT)])
def supervisor_register_verify(payload: SupervisorOtpVerify):
    email = payload.email.strip().lower(); marker = "SUPERVISOR"; now = datetime.now(timezone.utc).timestamp(); incorrect = False
    with db() as c:
        if c.execute("SELECT COUNT(*) n FROM supervisor_users").fetchone()["n"]:
            raise HTTPException(409, "A Supervisor account is already registered. Please log in with OTP.")
        challenge = c.execute("SELECT * FROM citizen_otps WHERE email=? AND phone=? AND purpose='supervisor_register' ORDER BY id DESC LIMIT 1", (email, marker)).fetchone()
        pending = c.execute("SELECT * FROM supervisor_pending_registration WHERE email=?", (email,)).fetchone()
        if not challenge or challenge["expires_at"] < now or not pending:
            raise HTTPException(400, "OTP expired or registration session not found. Start again.")
        if challenge["attempts"] >= 5:
            raise HTTPException(429, "OTP attempts exceeded. Request a new OTP.")
        if not hmac.compare_digest(challenge["otp_hash"], _otp_hash(email, marker, payload.otp.strip())):
            c.execute("UPDATE citizen_otps SET attempts=attempts+1 WHERE id=?", (challenge["id"],)); incorrect = True
        else:
            c.execute("INSERT INTO supervisor_users(full_name,email,email_verified,created_at) VALUES(?,?,1,?)", (pending["full_name"], email, datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
            c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=? AND purpose LIKE 'supervisor_%'", (email, marker))
            c.execute("DELETE FROM supervisor_pending_registration WHERE email=?", (email,))
            user = c.execute("SELECT id,full_name,email FROM supervisor_users WHERE email=?", (email,)).fetchone()
    if incorrect:
        raise HTTPException(400, "Incorrect OTP. Please try again.")
    token = secrets.token_urlsafe(36); _store_auth_session(token, {"role":"supervisor", "identifier":email, "department":"", "anonymous":False, "supervisor_id":user["id"], "full_name":user["full_name"], "expires":now+SESSION_TTL})
    return {"access_token":token,"token_type":"bearer","role":"supervisor","anonymous":False,"user":{"identifier":email,"full_name":user["full_name"],"role":"supervisor"}}

@app.post("/api/auth/supervisor/otp-login/start", dependencies=[Depends(OTP_REQUEST_LIMIT)])
def supervisor_otp_login_start(payload: SupervisorOtpStart):
    email = payload.email.strip().lower()
    with db() as c:
        user = c.execute("SELECT full_name FROM supervisor_users WHERE email=?", (email,)).fetchone()
    if not user:
        raise HTTPException(404, "No Supervisor account found for this email address.")
    return _supervisor_issue_otp(email, "supervisor_login", user["full_name"])

@app.post("/api/auth/supervisor/otp-login/verify", dependencies=[Depends(OTP_VERIFY_LIMIT)])
def supervisor_otp_login_verify(payload: SupervisorOtpVerify):
    email = payload.email.strip().lower(); marker = "SUPERVISOR"; now = datetime.now(timezone.utc).timestamp(); incorrect = False
    with db() as c:
        challenge = c.execute("SELECT * FROM citizen_otps WHERE email=? AND phone=? AND purpose='supervisor_login' ORDER BY id DESC LIMIT 1", (email, marker)).fetchone()
        user = c.execute("SELECT id,full_name,email FROM supervisor_users WHERE email=?", (email,)).fetchone()
        if not challenge or challenge["expires_at"] < now or not user:
            raise HTTPException(400, "OTP expired or Supervisor account not found. Request a new OTP.")
        if challenge["attempts"] >= 5:
            raise HTTPException(429, "OTP attempts exceeded. Request a new OTP.")
        if not hmac.compare_digest(challenge["otp_hash"], _otp_hash(email, marker, payload.otp.strip())):
            c.execute("UPDATE citizen_otps SET attempts=attempts+1 WHERE id=?", (challenge["id"],)); incorrect = True
        else:
            c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=? AND purpose LIKE 'supervisor_%'", (email, marker))
    if incorrect:
        raise HTTPException(400, "Incorrect OTP. Please try again.")
    token = secrets.token_urlsafe(36); _store_auth_session(token, {"role":"supervisor", "identifier":email, "department":"", "anonymous":False, "supervisor_id":user["id"], "full_name":user["full_name"], "expires":now+SESSION_TTL})
    return {"access_token":token,"token_type":"bearer","role":"supervisor","anonymous":False,"user":{"identifier":email,"full_name":user["full_name"],"role":"supervisor"}}

def _citizen_owns_grievance(c, citizen_id, grievance_id):
    if not citizen_id:
        return False
    return c.execute("SELECT 1 FROM citizen_grievance_links WHERE grievance_id=? AND citizen_id=?", (grievance_id, citizen_id)).fetchone() is not None


def _ensure_citizen_grievance_record(c, session, grievance):
    """Keep a submitted grievance linked to its authenticated citizen account.

    The grievance itself is stored once in the central grievances table. This
    ownership link powers the citizen's private My Grievances view.
    """
    citizen_id = session.get("citizen_id")
    if not citizen_id or not grievance:
        return None
    c.execute("INSERT OR IGNORE INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)",
              (grievance["id"], citizen_id))
    c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) "
              "ON CONFLICT(grievance_id) DO NOTHING",
              (grievance["id"], grievance["status"], datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    citizen = c.execute("SELECT * FROM citizen_users WHERE id=?", (citizen_id,)).fetchone()
    existing_notice = c.execute("SELECT 1 FROM citizen_notifications WHERE citizen_id=? AND grievance_id=? "
                                "AND message LIKE ? LIMIT 1",
                                (citizen_id, grievance["id"], f"%{grievance['id']}%was submitted%" )).fetchone()
    if not existing_notice:
        c.execute("INSERT INTO citizen_notifications(citizen_id,grievance_id,message,created_at) VALUES(?,?,?,?)",
                  (citizen_id, grievance["id"],
                   f"Your grievance {grievance['id']} was submitted. Current status: {grievance['status']}.",
                   datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    return dict(citizen) if citizen else None

def _record_and_deliver_status_change(c, grievance_id, new_status):
    link = c.execute("SELECT citizen_id FROM citizen_grievance_links WHERE grievance_id=?", (grievance_id,)).fetchone()
    if not link:
        return None
    citizen = c.execute("SELECT * FROM citizen_users WHERE id=?", (link["citizen_id"],)).fetchone()
    grievance = c.execute("SELECT department FROM grievances WHERE id=?", (grievance_id,)).fetchone()
    if not citizen:
        return None
    message = f"Your grievance {grievance_id} status is now {new_status}."
    c.execute("INSERT INTO citizen_notifications(citizen_id,grievance_id,message,created_at) VALUES(?,?,?,?)",
              (citizen["id"], grievance_id, message, datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) ON CONFLICT(grievance_id) DO UPDATE SET last_status=excluded.last_status,updated_at=excluded.updated_at",
              (grievance_id, new_status, datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    return dict(citizen), (grievance["department"] if grievance else "")

@app.get("/api/citizen/my-grievances")
def citizen_my_grievances(session=Depends(require_role("citizen"))):
    citizen_id=session.get("citizen_id")
    if not citizen_id: return {"grievances":[],"notifications":[]}
    with db() as c:
        rows=c.execute("SELECT g.* FROM grievances g JOIN citizen_grievance_links l ON l.grievance_id=g.id WHERE l.citizen_id=? ORDER BY g.created_at DESC",(citizen_id,)).fetchall()
        for row in rows:
            seen=c.execute("SELECT last_status FROM citizen_status_seen WHERE grievance_id=?",(row["id"],)).fetchone()
            if seen and seen["last_status"]!=row["status"]:
                c.execute("INSERT INTO citizen_notifications(citizen_id,grievance_id,message,created_at) VALUES(?,?,?,?)",(citizen_id,row["id"],f"Your grievance {row['id']} status changed from {seen['last_status']} to {row['status']}.",datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
            c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) ON CONFLICT(grievance_id) DO UPDATE SET last_status=excluded.last_status,updated_at=excluded.updated_at",(row["id"],row["status"],datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
        notes=c.execute("SELECT * FROM citizen_notifications WHERE citizen_id=? ORDER BY id DESC LIMIT 50",(citizen_id,)).fetchall()
        cfg = _provider_settings()
        channels = []
        if cfg["brevo_key"] and cfg["brevo_sender"]: channels.append("email")
        note = ("External status notifications are configured for email.") if channels else "External email delivery is not configured yet."
        return {"grievances":[dict(r) for r in rows],"notifications":[dict(n) for n in notes],"delivery_note":note}

@app.get("/api/citizen/my-grievances/{gid}/timeline")
def citizen_grievance_timeline(gid: str, session=Depends(require_role("citizen"))):
    """Return a citizen-safe timeline for a grievance owned by the signed-in citizen."""
    citizen_id = session.get("citizen_id")
    with db() as c:
        grievance = c.execute(
            "SELECT id, created_at, status FROM grievances WHERE id=?", (gid,)
        ).fetchone()
        if not grievance:
            raise HTTPException(404, "Grievance not found.")
        if not _citizen_owns_grievance(c, citizen_id, gid):
            raise HTTPException(403, "You can only track grievances submitted from your account.")
        audit_rows = c.execute(
            "SELECT timestamp, action, reasoning FROM audit WHERE grievance_id=? ORDER BY id",
            (gid,),
        ).fetchall()

    events = [{
        "timestamp": grievance["created_at"],
        "title": "Grievance submitted",
        "description": "Your grievance was received and a reference number was created.",
        "status": "Submitted",
    }]
    labels = {
        "INTAKE_CLASSIFIED": ("Details reviewed", "The grievance details were analysed for category and routing."),
        "DUPLICATE_GROUPED": ("Related reports checked", "The system checked for related reports. Your reference remains active."),
        "ROUTED": ("Forwarded to department", "The grievance was routed to the responsible department."),
        "STATUS_UPDATED": ("Status updated", "The department updated the grievance status."),
        "DISPUTE_REOPENED": ("Review requested", "Your dispute was recorded and the grievance was sent for human review."),
        "RESOLUTION_APPROVED": ("Resolution recorded", "A resolution decision was recorded by the department."),
    }
    for row in audit_rows:
        action = row["action"] or ""
        title, description = labels.get(action, ("Case activity recorded", "An update was recorded for your grievance."))
        status = None
        if action == "STATUS_UPDATED":
            match = re.search(r"status to ([A-Za-z ]+?)(?:\.|$)", row["reasoning"] or "", re.I)
            if match:
                status = match.group(1).strip()
                title = f"Status changed to {status}"
        elif action == "DISPUTE_REOPENED":
            status = "Human Review"
        events.append({"timestamp": row["timestamp"], "title": title, "description": description, "status": status})
    return {"grievance_id": gid, "current_status": grievance["status"], "events": events}

@app.post("/api/auth/login", dependencies=[Depends(AUTH_LOGIN_LIMIT)])
def auth_login(payload: LoginIn):
    role = payload.role.lower().strip()
    identifier = payload.identifier.strip()
    if role not in ("citizen", "officer", "supervisor"):
        raise HTTPException(400, "Choose Citizen, Department Officer or Supervisor.")
    if role == "citizen":
        valid = hmac.compare_digest(identifier.lower(), DEMO_CITIZEN_ID.lower()) and hmac.compare_digest(payload.password, DEMO_CITIZEN_PASSWORD)
        department = ""
    elif role == "officer":
        managed_officer = _managed_officer_for_login(identifier, payload.password, payload.department)
        if managed_officer:
            valid = True
            department = managed_officer["department"]
        else:
            assigned_department = _officer_department_for_credentials(identifier, payload.password, payload.department)
            valid = assigned_department is not None
            department = assigned_department or ""
        if not valid and hmac.compare_digest(identifier.lower(), DEMO_OFFICER_ID.lower()) and hmac.compare_digest(payload.password, DEMO_OFFICER_PASSWORD):
            raise HTTPException(403, "You are not authorized to access the selected department.")
    else:
        valid = bool(DEMO_SUPERVISOR_ID and DEMO_SUPERVISOR_PASSWORD) and hmac.compare_digest(identifier.lower(), DEMO_SUPERVISOR_ID.lower()) and hmac.compare_digest(payload.password, DEMO_SUPERVISOR_PASSWORD)
        department = "District Oversight"
    if not valid:
        raise HTTPException(401, "Invalid login details. Please check your ID and password.")
    token = secrets.token_urlsafe(36)
    user = {"role": role, "identifier": identifier, "department": department,
            "anonymous": bool(payload.anonymous) if role == "citizen" else False,
            "expires": datetime.now(timezone.utc).timestamp() + SESSION_TTL}
    if role == "officer" and managed_officer:
        user["department_id"] = managed_officer["department_id"]
        user["taluka_id"] = managed_officer["taluka_id"]
        user["taluka"] = managed_officer["taluka_name"]
        user["must_change_password"] = bool(managed_officer["must_change_password"])
    # The built-in demo citizen previously had no citizen_users row / citizen_id.
    # That meant submissions were saved globally but could not appear in the
    # account-scoped My Grievances query. Give the demo account a stable owner ID.
    if role == "citizen":
        demo_email = identifier.lower().strip()
        demo_phone = "DEMO-" + hashlib.sha256(demo_email.encode("utf-8")).hexdigest()[:20]
        with db() as c:
            citizen_row = c.execute("SELECT id,full_name FROM citizen_users WHERE email=?", (demo_email,)).fetchone()
            if not citizen_row:
                c.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",
                          ("Demo Citizen", demo_email, demo_phone, 1, 0, datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
                citizen_row = c.execute("SELECT id,full_name FROM citizen_users WHERE email=?", (demo_email,)).fetchone()
            user["citizen_id"] = citizen_row["id"]
            user["full_name"] = citizen_row["full_name"]
            # Recover demo-account submissions made before this owner link existed.
            legacy_rows = c.execute("SELECT grievance_id FROM grievance_idempotency WHERE scope=? AND grievance_id IS NOT NULL",
                                    (demo_email,)).fetchall()
            for legacy in legacy_rows:
                c.execute("INSERT OR IGNORE INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)",
                          (legacy["grievance_id"], citizen_row["id"]))
                grievance = c.execute("SELECT status FROM grievances WHERE id=?", (legacy["grievance_id"],)).fetchone()
                if grievance:
                    c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) ON CONFLICT(grievance_id) DO NOTHING",
                              (legacy["grievance_id"], grievance["status"], datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    _store_auth_session(token, user)
    return {"access_token": token, "token_type": "bearer", "role": role,
            "department": department, "anonymous": user["anonymous"],
            "user": {"identifier": identifier, "role": role, "department": department,
                     "taluka": user.get("taluka", ""), "must_change_password": user.get("must_change_password", False)}}

@app.get("/api/auth/me")
def auth_me(authorization: str = Header(default="")):
    session = resolve_session(authorization)
    if not session: raise HTTPException(401, "Session expired. Please log in again.")
    return {"role": session["role"], "identifier": session["identifier"],
            "department": session["department"], "anonymous": session["anonymous"],
            "full_name": session.get("full_name", ""), "citizen_id": session.get("citizen_id")}

@app.post("/api/auth/logout")
def auth_logout(authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ").strip()
    _delete_auth_session(token)
    return {"ok": True}

class ComplaintIn(BaseModel):
    name: str = Field(default="Citizen", max_length=100)
    language: str = Field(default="English", max_length=20)
    description: str = Field(min_length=5, max_length=10000)
    location: str = Field(default="Not specified", max_length=250)
    urgency: str = Field(default="Medium", pattern=r"^(Low|Medium|High|Critical)$")
    category_id: Optional[str] = Field(default=None, max_length=32)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    taluka_id: str = Field(default="", max_length=16)
    confirmed: bool = False

class DuplicateCheckIn(BaseModel):
    description: str = Field(min_length=5, max_length=10000)
    location: str = Field(default="Not specified", max_length=250)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)

class StatusIn(BaseModel):
    status: str = Field(pattern=r"^(Assigned|In Progress|Resolved|Human Review|Escalated)$")
class DisputeIn(BaseModel):
    reason: str = Field(default="Citizen disputes the resolution", max_length=1000)

def classify(text):
    t = text.lower()
    rules = [
        ("WATER", ["water", "पाणी", "नळ", "पाणीपुरवठा"]),
        ("ELECTRICITY", ["electric", "light", "power", "वीज", "लाईट", "दिवे"]),
        ("SANITATION", ["garbage", "waste", "drain", "कचरा", "स्वच्छता", "गटार"]),
        ("ROADS", ["road", "pothole", "रस्ता", "खड्डा"]),
        ("EDUCATION", ["college", "school", "शाळा", "महाविद्यालय"]),
        ("HEALTH", ["hospital", "health", "आरोग्य", "दवाखाना"]),
        ("SAFETY", SENSITIVE_TERMS),
    ]
    for cid, terms in rules:
        if any(x in t for x in terms): return cid
    return "OTHER"

class OfficerCreateIn(BaseModel):
    department: str = Field(min_length=2, max_length=120)
    display_name: str = Field(min_length=2, max_length=120)
    max_open_cases: int = Field(default=20, ge=1, le=500)
    taluka_id: str = Field(min_length=2, max_length=20)


class OfficerUpdateIn(BaseModel):
    department: Optional[str] = Field(default=None, min_length=2, max_length=120)
    display_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    availability: Optional[str] = Field(default=None, pattern=r"^(AVAILABLE|BUSY|ON_LEAVE)$")
    max_open_cases: Optional[int] = Field(default=None, ge=1, le=500)
    verification_status: Optional[str] = Field(default=None, pattern=r"^(PENDING|VERIFIED|REJECTED|DEMO)$")
    verification_reference: Optional[str] = Field(default=None, max_length=300)

class OfficerAssignIn(BaseModel):
    officer_id: str = Field(min_length=3, max_length=64)


def _officer_workload(c, officer):
    row = c.execute("SELECT COUNT(*) n FROM grievances WHERE assigned_to=? AND status NOT IN ('Resolved','Closed')", (officer["officer_id"],)).fetchone()
    pending = int(row["n"] or 0)
    return {**dict(officer), "pending_cases": pending, "available_capacity": max(0, int(officer["max_open_cases"])-pending)}


def _sync_officer_to_assignment_roster(c, officer):
    """Keep supervisor-managed officers visible to the automatic workload router."""
    department_name = officer["department"]
    department_row = c.execute(
        "SELECT department_id FROM officer_roster WHERE department_name=? ORDER BY department_id LIMIT 1",
        (department_name,),
    ).fetchone()
    if not department_row:
        # Resolve canonical departments from the department directory, including departments
        # that do not yet have a seeded demo officer in the roster.
        directory_path = os.path.join(os.path.dirname(__file__), "data", "department_directory.csv")
        with open(directory_path, encoding="utf-8-sig", newline="") as directory_file:
            match = next((r for r in csv.DictReader(directory_file) if r.get("department_name") == department_name), None)
        if not match:
            raise HTTPException(400, "Department is not present in the canonical department directory.")
        department_id = match["department_id"]
    else:
        department_id = department_row["department_id"]
    c.execute(
        """INSERT INTO officer_roster(officer_id,department_id,department_name,display_name,availability,max_open_cases,is_demo,verification_status,verification_reference)
           VALUES(?,?,?,?,?,?,?,?,?)
           ON CONFLICT(officer_id) DO UPDATE SET department_id=excluded.department_id,
           department_name=excluded.department_name,display_name=excluded.display_name,
           availability=excluded.availability,max_open_cases=excluded.max_open_cases,is_demo=excluded.is_demo,
           verification_status=excluded.verification_status,verification_reference=excluded.verification_reference""",
        (officer["officer_id"], department_id, department_name, officer["display_name"],
         officer["availability"], officer["max_open_cases"], officer["is_demo"], officer["verification_status"], officer["verification_reference"]),
    )

@app.get("/api/supervisor/departments")
def supervisor_departments(session=Depends(require_role("supervisor"))):
    directory_path = os.path.join(os.path.dirname(__file__), "data", "department_directory.csv")
    with open(directory_path, encoding="utf-8-sig", newline="") as f:
        departments = [{"department_id": r["department_id"], "name": r["department_name"]} for r in csv.DictReader(f)]
    return {"departments": departments}

@app.get("/api/supervisor/departments/{department_id}/talukas")
def supervisor_department_talukas(department_id: str, session=Depends(require_role("supervisor"))):
    path = os.path.join(os.path.dirname(__file__), "data", "department_taluka_mapping.csv")
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("department_id") == department_id and str(r.get("is_active", "true")).lower() == "true"]
    if not rows:
        raise HTTPException(404, "No talukas are mapped to this department.")
    return {"talukas": [{"taluka_id": r["taluka_id"], "name": r["taluka_name"]} for r in rows]}

@app.get("/api/supervisor/officers")
def supervisor_list_officers(session=Depends(require_role("supervisor"))):
    with db() as c:
        rows=c.execute("SELECT * FROM managed_officers ORDER BY department,display_name").fetchall()
        return {"officers":[_officer_workload(c,r) for r in rows]}

@app.post("/api/supervisor/officers")
def supervisor_create_officer(payload: OfficerCreateIn, session=Depends(require_role("supervisor"))):
    now=datetime.now(timezone.utc).isoformat()
    directory_path = os.path.join(os.path.dirname(__file__), "data", "department_directory.csv")
    with open(directory_path, encoding="utf-8-sig", newline="") as f:
        department_row = next((r for r in csv.DictReader(f) if r["department_name"] == payload.department), None)
    if not department_row:
        raise HTTPException(400, "Choose a department from the department directory.")
    mapping_path = os.path.join(os.path.dirname(__file__), "data", "department_taluka_mapping.csv")
    with open(mapping_path, encoding="utf-8-sig", newline="") as f:
        taluka_row = next((r for r in csv.DictReader(f) if r.get("department_id") == department_row["department_id"] and r.get("taluka_id") == payload.taluka_id and str(r.get("is_active", "true")).lower() == "true"), None)
    if not taluka_row:
        raise HTTPException(400, "Choose a taluka allocated to the selected department.")
    with db() as c:
        latest = c.execute("SELECT officer_id FROM managed_officers WHERE department_id=? ORDER BY officer_id DESC", (department_row["department_id"],)).fetchall()
        used = []
        for row in latest:
            match = re.fullmatch(re.escape(department_row["department_id"]) + r"-OFF-(\d+)", row["officer_id"])
            if match: used.append(int(match.group(1)))
        officer_id = f"{department_row['department_id']}-OFF-{(max(used, default=0)+1):03d}"
        initial_password = officer_id
        password_hash = _hash_officer_password(initial_password)
        try:
            c.execute("""INSERT INTO managed_officers(officer_id,department,display_name,availability,max_open_cases,is_demo,verification_status,verification_reference,created_at,updated_at,department_id,taluka_id,taluka_name,password_hash,must_change_password)
                         VALUES(?,?,?,'AVAILABLE',?,0,'VERIFIED','SUPERVISOR_CREATED',?,?,?,?,?,?,0)""",
                      (officer_id,payload.department,payload.display_name,payload.max_open_cases,now,now,department_row["department_id"],payload.taluka_id,taluka_row["taluka_name"],password_hash))
        except sqlite3.IntegrityError:
            raise HTTPException(409,"Could not create a unique Officer ID. Please retry.")
        created = c.execute("SELECT * FROM managed_officers WHERE officer_id=?", (officer_id,)).fetchone()
        _sync_officer_to_assignment_roster(c, created)
    return {"ok":True,"officer_id":officer_id,"initial_password":initial_password,"department_id":department_row["department_id"],"department":payload.department,"taluka_id":payload.taluka_id,"taluka":taluka_row["taluka_name"],"max_open_cases":payload.max_open_cases,"must_change_password":False,"message":"Officer account created. Share the initial credentials securely with the officer."}

@app.patch("/api/supervisor/officers/{officer_id}")
def supervisor_update_officer(officer_id: str, payload: OfficerUpdateIn, session=Depends(require_role("supervisor"))):
    updates=payload.model_dump(exclude_unset=True)
    if not updates: raise HTTPException(400,"Provide at least one field to update.")
    if "department" in updates and updates["department"] not in DEPARTMENTS:
        raise HTTPException(400,"Choose a department from the department directory.")
    with db() as c:
        row=c.execute("SELECT * FROM managed_officers WHERE officer_id=?",(officer_id,)).fetchone()
        if not row: raise HTTPException(404,"Officer not found.")
        if updates.get('verification_status') == 'VERIFIED' and not (updates.get('verification_reference') or row['verification_reference'] or '').strip():
            raise HTTPException(400,"A verification reference is required before marking an officer VERIFIED.")
        fields=", ".join(f"{k}=?" for k in updates)
        c.execute(f"UPDATE managed_officers SET {fields},updated_at=? WHERE officer_id=?",(*updates.values(),datetime.now(timezone.utc).isoformat(),officer_id))
        updated = c.execute("SELECT * FROM managed_officers WHERE officer_id=?", (officer_id,)).fetchone()
        _sync_officer_to_assignment_roster(c, updated)
        return {"ok":True,"officer":_officer_workload(c,updated),"assignment_roster_synced":True}

@app.post("/api/supervisor/grievances/{gid}/assign")
def supervisor_assign_officer(gid: str, payload: OfficerAssignIn, session=Depends(require_role("supervisor"))):
    with db() as c:
        grievance=c.execute("SELECT * FROM grievances WHERE id=?",(gid,)).fetchone()
        officer=c.execute("SELECT * FROM managed_officers WHERE officer_id=?",(payload.officer_id,)).fetchone()
        if not grievance: raise HTTPException(404,"Grievance not found.")
        if not officer: raise HTTPException(404,"Officer not found.")
        if officer["department"] != grievance["department"]: raise HTTPException(400,"Officer must belong to the grievance department.")
        if officer["availability"] != "AVAILABLE": raise HTTPException(409,"Officer is not available.")
        workload=_officer_workload(c,officer)
        if workload["available_capacity"] <= 0: raise HTTPException(409,"Officer has reached maximum open-case capacity.")
        c.execute("UPDATE grievances SET assigned_to=? WHERE id=?",(payload.officer_id,gid))
        audit(c,gid,"HUMAN_SUPERVISOR","supervisor-console",1.0,"OFFICER_ASSIGNED",f"Supervisor assigned case to {payload.officer_id}.")
        return {"ok":True,"grievance_id":gid,"assigned_to":payload.officer_id}

# Nominatim is deliberately called only by this backend proxy. The service URL can
# be switched without a frontend release, and successful reverse lookups are cached.
_NOMINATIM_LOCK = threading.Lock()
_NOMINATIM_LAST_REQUEST = 0.0
_NOMINATIM_USER_AGENT = os.getenv("NOMINATIM_USER_AGENT", "CivicResolve/1.0 (citizen grievance location verification)")

def _nanded_taluka_master():
    path = os.path.join(ROOT, "data", "talukas.csv")
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def _normalize_place(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())

def _reverse_geocode_photon(latitude, longitude):
    """Return a Nominatim-shaped address using Photon's GeoJSON response."""
    base = os.getenv("PHOTON_BASE_URL", "https://photon.komoot.io").rstrip("/")
    query = urllib.parse.urlencode({"lat": latitude, "lon": longitude, "lang": "en"})
    req = urllib.request.Request(f"{base}/reverse?{query}", headers={"User-Agent": _NOMINATIM_USER_AGENT, "Accept": "application/geo+json, application/json"})
    with urllib.request.urlopen(req, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    features = payload.get("features") or []
    if not features:
        raise ValueError("Photon returned no reverse-geocoding features")
    properties = features[0].get("properties") or {}
    district_values = [properties.get("district"), properties.get("county")]
    district = next((value for value in district_values if _normalize_place(value) in {"nanded", "nandeddistrict"}), next((value for value in district_values if value), ""))
    city = properties.get("city") or properties.get("town") or ""
    locality = properties.get("locality") or properties.get("name") or ""
    address = {
        "state_district": district,
        "district": district,
        "state": properties.get("state") or "",
        "country": properties.get("country") or "",
        "county": properties.get("county") or "",
        "city_district": properties.get("district") or "",
        "municipality": properties.get("municipality") or "",
        "town": properties.get("town") or city,
        "village": properties.get("village") or locality,
        "city": city,
        "suburb": properties.get("suburb") or "",
    }
    display_name = ", ".join(str(value) for value in (locality, city, properties.get("county"), properties.get("state"), properties.get("country")) if value)
    return {"address": address, "display_name": display_name}


def _reverse_geocode_nominatim(latitude, longitude):
    global _NOMINATIM_LAST_REQUEST
    cache_key = f"{latitude:.5f},{longitude:.5f}"
    with db() as c:
        cached = c.execute("SELECT response_json FROM geocode_cache WHERE cache_key=?", (cache_key,)).fetchone()
        if cached:
            return json.loads(cached["response_json"])
    base = os.getenv("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")
    query = urllib.parse.urlencode({"lat": latitude, "lon": longitude, "format": "jsonv2", "zoom": 18, "addressdetails": 1})
    req = urllib.request.Request(f"{base}/reverse?{query}", headers={"User-Agent": _NOMINATIM_USER_AGENT, "Accept": "application/json"})
    with _NOMINATIM_LOCK:
        wait = 1.05 - (time.monotonic() - _NOMINATIM_LAST_REQUEST)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=12) as response:
                raw = json.loads(response.read().decode("utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("address"), dict):
                raise ValueError("Nominatim returned an invalid reverse-geocoding response")
        except Exception as primary_error:
            logger.warning("Nominatim reverse geocoding failed; error_type=%s; http_status=%s", type(primary_error).__name__, getattr(primary_error, "code", None))
            _NOMINATIM_LAST_REQUEST = time.monotonic()
            wait = 1.05 - (time.monotonic() - _NOMINATIM_LAST_REQUEST)
            if wait > 0:
                time.sleep(wait)
            try:
                raw = _reverse_geocode_photon(latitude, longitude)
            except Exception as fallback_error:
                logger.warning("Photon reverse geocoding fallback failed; error_type=%s; http_status=%s", type(fallback_error).__name__, getattr(fallback_error, "code", None))
                _NOMINATIM_LAST_REQUEST = time.monotonic()
                raise HTTPException(503, "Location lookup is temporarily unavailable. Please choose your Nanded taluka manually.") from fallback_error
        _NOMINATIM_LAST_REQUEST = time.monotonic()
    address = raw.get("address") or {}
    district_values = [address.get("state_district"), address.get("district"), address.get("county")]
    district = next((value for value in district_values if _normalize_place(value) in {"nanded", "nandeddistrict"}), next((value for value in district_values if value), ""))
    state = address.get("state") or ""
    country = address.get("country") or ""
    district_ok = any(_normalize_place(value) in {"nanded", "nandeddistrict"} for value in district_values)
    state_ok = _normalize_place(state) in {"maharashtra"}
    country_ok = _normalize_place(country) in {"india"}
    if not (district_ok and state_ok and country_ok):
        result = {"valid": False, "message": "This location is outside Nanded district. Select a location within one of the 16 Nanded talukas.", "district": district, "state": state}
    else:
        candidates = [address.get(k) for k in ("county", "city_district", "municipality", "town", "village", "city", "suburb") if address.get(k) and _normalize_place(address.get(k)) not in {"nanded", "nandeddistrict"}]
        master = _nanded_taluka_master()
        matched = next((row for row in master if any(_normalize_place(row["taluka_name"]) == _normalize_place(candidate) or _normalize_place(row["taluka_name"]) in _normalize_place(candidate) for candidate in candidates)), None)
        # Some OSM records identify the taluka as county while the district is state_district.
        if not matched:
            matched = next((row for row in master if any(_normalize_place(candidate) in _normalize_place(row["taluka_name"]) for candidate in candidates)), None)
        if not matched:
            result = {"valid": False, "message": "Nanded district was detected, but the taluka could not be confirmed. Please select your taluka manually.", "district": district, "state": state}
        else:
            locality = next((address.get(k) for k in ("village", "town", "city", "suburb", "neighbourhood", "road") if address.get(k)), matched["taluka_name"])
            result = {"valid": True, "district": "Nanded", "taluka_id": matched["taluka_id"], "taluka": matched["taluka_name"], "locality": locality, "display_name": raw.get("display_name", ""), "latitude": latitude, "longitude": longitude, "attribution": "© OpenStreetMap contributors"}
    with db() as c:
        c.execute("INSERT OR REPLACE INTO geocode_cache(cache_key,response_json,cached_at) VALUES(?,?,?)", (cache_key, json.dumps(result, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
    return result

@app.get("/api/location/talukas")
def location_talukas():
    return {"district": "Nanded", "talukas": _nanded_taluka_master()}

@app.get("/api/location/reverse")
def reverse_location(latitude: float, longitude: float):
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise HTTPException(400, "Invalid GPS coordinates.")
    return _reverse_geocode_nominatim(latitude, longitude)

@app.get("/api/health")
def health():
    """Liveness probe: confirms that the API process is responding."""
    return {"status":"ok", "service":"CivicResolve AI"}

@app.get("/api/health/ready")
def readiness():
    """Readiness probe: checks the primary database without exposing secrets."""
    try:
        with db() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status":"ready", "service":"CivicResolve AI", "checks":{"database":"ok"}}
    except Exception:
        raise HTTPException(503, "Service is not ready: database check failed.")

@app.get("/api/dashboard")
def dashboard(session=Depends(require_staff)):
    with db() as c:
        rows = c.execute("SELECT * FROM grievances ORDER BY created_at DESC").fetchall()
        data = [dict(r) for r in rows]
        if session.get("role") == "officer":
            data = [item for item in data if staff_can_access_grievance(session, item)]
        import agentic
        for item in data:
            cat = agentic.STORE.cats.get(item.get("category_id", ""), {})
            if item.get("sensitive") or cat.get("sensitive") or cat.get("identity_hiding"):
                item["name"] = "(protected citizen)"
        return {
            "total":len(data),
            "pending":sum(r["status"] not in ("Resolved","Closed") for r in data),
            "sensitive":sum(r["sensitive"] for r in data),
            "resolved":sum(r["status"] == "Resolved" for r in data),
            "review":sum(r["status"] == "Human Review" for r in data),
            "department": session.get("department", "") if session.get("role") == "officer" else "All Departments",
            "grievances":data[:100]
        }

@app.get("/api/categories")
def categories():
    import agentic
    return [{"id":k, "name":v["name"], "subcategory":v.get("subcategory", ""),
             "department":v["dept"], "department_id":v.get("dept_id"),
             "sla_days":v["sla"], "default_priority":v.get("default_priority", "MEDIUM"),
             "policy_note":v.get("policy_note", ""), "sensitive":v["sensitive"],
             "identity_hiding":v["identity_hiding"], "auto_resolution":v["auto"],
             "default_assignee":v.get("default_assignee") or None}
            for k, v in agentic.STORE.cats.items()]

@app.post("/api/grievances/duplicate-check")
def check_possible_duplicates(payload: DuplicateCheckIn, session=Depends(require_role("citizen"))):
    """Suggest related active or historical cases before a citizen submits."""
    def tokens(value):
        return set(re.findall(r"[a-zA-Z]{3,}|[\u0900-\u097F]{2,}", (value or "").lower()))

    incoming_tokens = tokens(payload.description)
    incoming_category = classify(payload.description)
    incoming_location = re.sub(r"[^\w\u0900-\u097F]", "", (payload.location or "").lower())
    matches = []
    with db() as c:
        rows = c.execute("""SELECT id, category_id, category, description, location, status,
                            department, created_at, sensitive, latitude, longitude
                            FROM grievances ORDER BY created_at DESC LIMIT 1000""").fetchall()
        for row in rows:
            # Only compare like-for-like issue categories to avoid noisy suggestions.
            if row["category_id"] != incoming_category:
                continue
            old_location = re.sub(r"[^\w\u0900-\u097F]", "", (row["location"] or "").lower())
            same_location = bool(incoming_location and old_location and (
                incoming_location in old_location or old_location in incoming_location
            ))
            if payload.latitude is not None and payload.longitude is not None and row["latitude"] is not None and row["longitude"] is not None:
                # Haversine distance; nearby reports within 1 km count as same-area candidates.
                from math import radians, sin, cos, asin, sqrt
                lat1, lon1, lat2, lon2 = map(radians, (payload.latitude, payload.longitude, row["latitude"], row["longitude"]))
                dlat, dlon = lat2-lat1, lon2-lon1
                distance = 6371000 * 2 * asin(sqrt(sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2))
                same_location = same_location or distance <= 1000
            if not same_location:
                continue
            old_tokens = tokens(row["description"])
            union = incoming_tokens | old_tokens
            jaccard = len(incoming_tokens & old_tokens) / max(1, len(union))
            containment = len(incoming_tokens & old_tokens) / max(1, min(len(incoming_tokens), len(old_tokens)))
            similarity = max(jaccard, containment * 0.72)
            if similarity < 0.30:
                continue
            matches.append({
                "id": row["id"], "category": row["category"],
                "description": "Protected complaint (details hidden)" if row["sensitive"] else row["description"],
                "location": row["location"], "status": row["status"],
                "department": row["department"], "created_at": row["created_at"],
                "similarity": round(similarity, 2), "protected": bool(row["sensitive"])
            })
    matches.sort(key=lambda item: (item["similarity"], item["created_at"] or ""), reverse=True)
    return {"matches": matches[:3], "checked_category": incoming_category,
            "message": "Possible related grievances found." if matches else "No close match found."}

@app.post("/api/grievances")
def create(payload: ComplaintIn, session=Depends(require_role("citizen")),
           idempotency_key: str = Header(default="", alias="Idempotency-Key")):
    if not payload.confirmed:
        raise HTTPException(400, "Citizen confirmation is required. Review the AI draft before submitting.")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{16,128}", idempotency_key or ""):
        raise HTTPException(400, "A valid Idempotency-Key header is required for grievance submission.")
    taluka_master = {row["taluka_id"]: row for row in _nanded_taluka_master()}
    selected_taluka = taluka_master.get(payload.taluka_id)
    if not selected_taluka:
        raise HTTPException(400, "Choose a valid taluka from the 16 Nanded district talukas before submitting.")
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(400, "Both GPS coordinates are required for location verification.")
    if payload.latitude is not None and payload.longitude is not None:
        verified_location = _reverse_geocode_nominatim(payload.latitude, payload.longitude)
        if not verified_location.get("valid") or verified_location.get("taluka_id") != payload.taluka_id:
            raise HTTPException(400, "Your GPS location does not match the selected Nanded taluka. Detect your location again or submit with a manually selected taluka and no GPS coordinates.")
    # Keep the structured taluka in the canonical location string used by existing routing.
    if selected_taluka["taluka_name"].casefold() not in (payload.location or "").casefold():
        payload.location = f"{payload.location}, {selected_taluka['taluka_name']}, Nanded"
    scope = str(session.get("citizen_id") or session.get("identifier") or "anonymous")
    payload_data = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    payload_hash = hashlib.sha256(json.dumps(payload_data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    # Reserve the key before the AI pipeline runs. A repeated request can never
    # create a second ticket while the first request is being processed.
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        existing = c.execute("SELECT payload_hash,response_json,grievance_id FROM grievance_idempotency WHERE scope=? AND idempotency_key=?", (scope,idempotency_key)).fetchone()
        if existing:
            if existing["payload_hash"] != payload_hash:
                raise HTTPException(409, "This submission key was already used with different complaint details. Please submit again.")
            if existing["response_json"]:
                cached_response = json.loads(existing["response_json"])
                cached_grievance = cached_response.get("grievance") or {}
                if cached_grievance:
                    saved_row = c.execute("SELECT * FROM grievances WHERE id=?", (cached_grievance.get("id"),)).fetchone()
                    if saved_row:
                        _ensure_citizen_grievance_record(c, session, saved_row)
                return cached_response
            # Recover a committed grievance when the process stopped after the
            # ticket ID was checkpointed but before the response was cached.
            if existing["grievance_id"]:
                recovered = c.execute("SELECT * FROM grievances WHERE id=?", (existing["grievance_id"],)).fetchone()
                if recovered:
                    _ensure_citizen_grievance_record(c, session, recovered)
                    response = {"grievance":dict(recovered), "message":"Your previously submitted grievance was recovered and linked to your account.",
                                "status_label":recovered["status"], "agent_summary":"Recovered from the saved submission record.",
                                "decision":{}, "trace_id":None}
                    c.execute("UPDATE grievance_idempotency SET response_json=? WHERE scope=? AND idempotency_key=?",
                              (json.dumps(response, ensure_ascii=False),scope,idempotency_key))
                    return response
            raise HTTPException(409, "This complaint submission is already being processed. Please wait and refresh tracking.")
        c.execute("INSERT INTO grievance_idempotency(scope,idempotency_key,payload_hash,response_json,created_at) VALUES(?,?,?,NULL,?)",
                  (scope,idempotency_key,payload_hash,datetime.now(timezone.utc).replace(tzinfo=None).isoformat()))
    try:
        # One pipeline for the Citizen Portal and Agent Desk: no hardcoded category bypass.
        import agentic
        draft = agentic.analyze_cached(payload.description, payload.language, payload.location)
        selected_category_id = payload.category_id if payload.category_id and payload.category_id in agentic.STORE.cats else draft["category"]["id"]
        citizen_name = "Anonymous Citizen" if session.get("anonymous") else (session.get("full_name") or payload.name)
        result = agentic.run_pipeline(citizen_name, payload.language, payload.description,
            selected_category_id, payload.location, payload.urgency, draft["extraction"]["affected"], True, payload.latitude, payload.longitude)
        # Checkpoint the committed ticket ID immediately so a later retry can
        # reconstruct a response if notification/response caching is interrupted.
        with db() as c:
            c.execute("UPDATE grievance_idempotency SET grievance_id=? WHERE scope=? AND idempotency_key=? AND payload_hash=?",
                      (result["grievance_id"],scope,idempotency_key,payload_hash))
        with db() as c:
            row = c.execute("SELECT * FROM grievances WHERE id=?", (result["grievance_id"],)).fetchone()
            citizen_for_notice = _ensure_citizen_grievance_record(c, session, row)
        if citizen_for_notice:
            _send_status_notification(dict(citizen_for_notice), result["grievance_id"], row["status"], row["department"])
        response = {"grievance":dict(row), "message":result["message"], "status_label":result["status_label"],
                    "agent_summary":result["policy_reason"], "decision":result["decision"], "trace_id":result["trace_id"]}
        with db() as c:
            c.execute("UPDATE grievance_idempotency SET response_json=? WHERE scope=? AND idempotency_key=? AND payload_hash=?",
                      (json.dumps(response, ensure_ascii=False),scope,idempotency_key,payload_hash))
        return response
    except Exception:
        with db() as c:
            c.execute("DELETE FROM grievance_idempotency WHERE scope=? AND idempotency_key=? AND payload_hash=? AND response_json IS NULL",
                      (scope,idempotency_key,payload_hash))
        raise

@app.get("/api/grievances/{gid}")
def get_one(gid: str, session=Depends(require_staff)):
    with db() as c:
        row = c.execute("SELECT * FROM grievances WHERE id=?", (gid,)).fetchone()
        if not row: raise HTTPException(404, "Grievance not found")
        result = dict(row)
        if not staff_can_access_grievance(session, result):
            raise HTTPException(403, "You can view cases assigned to your department and allocated taluka only.")
        import agentic
        cat = agentic.STORE.cats.get(result.get("category_id", ""), {})
        if result.get("sensitive") or cat.get("sensitive") or cat.get("identity_hiding"):
            result["name"] = "(protected citizen)"
        return result

@app.get("/api/grievances/{gid}/trace")
def trace(gid: str, session=Depends(require_staff)):
    with db() as c:
        grievance = c.execute("SELECT department,location FROM grievances WHERE id=?", (gid,)).fetchone()
        if not grievance: raise HTTPException(404, "Grievance not found")
        if not staff_can_access_grievance(session, grievance):
            raise HTTPException(403, "You can view traces for your department and allocated taluka only.")
        rows = c.execute("SELECT * FROM audit WHERE grievance_id=? ORDER BY id", (gid,)).fetchall()
        return [dict(r) for r in rows]

@app.post("/api/grievances/{gid}/status")
def update_status(gid: str, payload: StatusIn, x_officer_key: str = Header(default=""), authorization: str = Header(default="")):
    allowed = {"Assigned", "In Progress", "Resolved", "Human Review", "Escalated"}
    transitions = {
        "Assigned": {"In Progress", "Human Review", "Escalated"},
        "Human Review": {"In Progress", "Escalated"},
        "In Progress": {"Human Review", "Escalated", "Resolved"},
        "Escalated": {"In Progress", "Human Review", "Resolved"},
        "Resolved": set(),
        "Closed": set(),
    }
    if payload.status not in allowed: raise HTTPException(400,"Invalid status")
    import agentic
    staff_session = agentic.officer(x_officer_key, authorization)
    with db() as c:
        row = c.execute("SELECT * FROM grievances WHERE id=?", (gid,)).fetchone()
        if not row: raise HTTPException(404,"Not found")
        if staff_session and staff_session.get("role") == "officer" and not staff_can_access_grievance(staff_session, dict(row)):
            raise HTTPException(403, "You can update cases assigned to your department and allocated taluka only.")
        previous_status = row["status"]
        if payload.status == previous_status:
            return {"ok": True, "status": previous_status, "notifications_sent": []}
        if payload.status not in transitions.get(previous_status, set()):
            raise HTTPException(409, f"Invalid status transition: {previous_status} -> {payload.status}. Use the dedicated human-review or citizen-dispute workflow where applicable.")
        cat = agentic.STORE.cats.get(row["category_id"], {})
        protected = bool(row["sensitive"] or cat.get("sensitive") or cat.get("identity_hiding"))
        if payload.status == "Resolved" and (protected or previous_status == "Human Review"):
            raise HTTPException(403,"Protected or human-review cases must be resolved through the dedicated officer review action with a resolution note.")
        c.execute("UPDATE grievances SET status=? WHERE id=?", (payload.status,gid))
        audit(c,gid,"HUMAN_SUPERVISOR" if staff_session and staff_session.get("role")=="supervisor" else "HUMAN_OFFICER","admin-console",1.0,"STATUS_UPDATED",f"Staff changed status to {payload.status}.")
        delivery = _record_and_deliver_status_change(c, gid, payload.status) if previous_status != payload.status else None
    delivered = []
    if delivery:
        delivered = _send_status_notification(delivery[0], gid, payload.status, delivery[1])
    return {"ok":True,"status":payload.status,"notifications_sent":delivered}

@app.post("/api/grievances/{gid}/dispute")
def dispute(gid: str, payload: DisputeIn, session=Depends(require_role("citizen"))):
    with db() as c:
        row = c.execute("SELECT * FROM grievances WHERE id=?", (gid,)).fetchone()
        if not row: raise HTTPException(404,"Not found")
        if not _citizen_owns_grievance(c, session.get("citizen_id"), gid):
            raise HTTPException(403, "You can only dispute your own grievance.")
        if row["status"] not in ("Resolved", "Closed"):
            raise HTTPException(409, "Only a resolved grievance can be disputed and reopened.")
        c.execute("UPDATE grievances SET status='Human Review', disputed=1 WHERE id=?", (gid,))
        # Keep the basic citizen portal and agentic dispute routes behaviorally aligned.
        # A reopened case must clear prior resolution confirmation and enter the human escalation trail.
        import agentic
        c.execute("UPDATE agent_meta SET confirmed_by_citizen=0, decision='REOPENED_BY_DISPUTE' WHERE grievance_id=?", (gid,))
        audit(c,gid,"CITIZEN","citizen-portal",1.0,"DISPUTE_REOPENED",payload.reason)
        agentic.dispatch(c, gid, "DISPUTE_REOPENED", "Grievance Redressal Officer", None, dict(reason=payload.reason))
        agentic.notify(c, gid, f"Your dispute for {gid} was recorded; a human officer will review.")
        delivery = _record_and_deliver_status_change(c, gid, "Human Review")
    delivered = []
    if delivery:
        delivered = _send_status_notification(delivery[0], gid, "Human Review", delivery[1])
    return {"ok":True,"message":"Dispute recorded; case reopened for human review.","notifications_sent":delivered}

@app.get("/api/insights")
def insights(session=Depends(require_staff)):
    with db() as c:
        if session.get("role") == "supervisor":
            rows = c.execute("SELECT department, COUNT(*) n FROM grievances GROUP BY department").fetchall()
        else:
            rows = c.execute("SELECT department, COUNT(*) n FROM grievances WHERE department=? GROUP BY department", (session.get("department"),)).fetchall()
        return {"departments":[dict(x) for x in rows],
                "alerts":[{"type":"SLA watch","message":"Review open cases approaching their configured SLA."},
                          {"type":"Policy","message":"Sensitive cases are held for human review; automated closure is blocked."}]}


# ---- ADDITIVE: agentic layer (RAG, policy gate, Langfuse, SLA prediction, tools). Nothing above was changed. ----
import agentic
agentic.install(app)

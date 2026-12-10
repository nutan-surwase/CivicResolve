from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, timedelta
import sqlite3, json, re, os, uuid, secrets, hashlib, hmac

ROOT = os.path.dirname(__file__)
# Load local environment settings before auth configuration is read.
_env_path = os.path.join(ROOT, ".env")
if os.path.exists(_env_path):
    for _line in open(_env_path, encoding="utf-8", errors="ignore"):
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))
DB = os.path.join(ROOT, "grievance.db")
app = FastAPI(title="CivicResolve AI API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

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

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS grievances(
            id TEXT PRIMARY KEY, name TEXT, language TEXT, category_id TEXT, category TEXT,
            description TEXT, location TEXT, urgency TEXT, status TEXT, department TEXT,
            sensitive INTEGER, duplicate_group TEXT, created_at TEXT, due_at TEXT,
            confidence REAL, resolution TEXT, disputed INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT, grievance_id TEXT, actor TEXT, model TEXT,
            confidence REAL, timestamp TEXT, action TEXT, reasoning TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
            phone TEXT NOT NULL UNIQUE, email_verified INTEGER DEFAULT 1, phone_verified INTEGER DEFAULT 1,
            created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_pending_registration(
            email TEXT NOT NULL, phone TEXT NOT NULL, full_name TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(email,phone))""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_otps(
            id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, phone TEXT NOT NULL,
            otp_hash TEXT NOT NULL, purpose TEXT NOT NULL, expires_at REAL NOT NULL,
            attempts INTEGER DEFAULT 0, created_at REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_grievance_links(
            grievance_id TEXT PRIMARY KEY, citizen_id INTEGER NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_status_seen(
            grievance_id TEXT PRIMARY KEY, last_status TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS citizen_notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT, citizen_id INTEGER NOT NULL, grievance_id TEXT NOT NULL,
            message TEXT NOT NULL, created_at TEXT NOT NULL, is_read INTEGER DEFAULT 0)""")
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
    now = datetime.utcnow()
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
    c.execute("""INSERT INTO grievances VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (gid, name, language, cat_id, cat[1], desc, location, urgency, status, cat[2], sensitive, dup, now.isoformat(), due.isoformat(), 0.91, "", 0))
    audit(c, gid, "AI_SYSTEM", "rule-engine+demo-llm", 0.91, "INTAKE_CLASSIFIED", f"Category={cat[1]}; department={cat[2]}; sensitive={bool(sensitive)}; human review gate applied.")
    if dup:
        audit(c, gid, "AI_SYSTEM", "duplicate-matcher", 0.86, "DUPLICATE_GROUPED", f"Possible related incident group {dup}; individual ticket retained.")
    if not seed:
        audit(c, gid, "AI_SYSTEM", "workflow-engine", 0.93, "ROUTED", "Mock assignment created; no external notification was sent.")
    return gid

def audit(c, gid, actor, model, confidence, action, reasoning):
    c.execute("INSERT INTO audit(grievance_id,actor,model,confidence,timestamp,action,reasoning) VALUES(?,?,?,?,?,?,?)",
              (gid, actor, model, confidence, datetime.utcnow().isoformat(), action, reasoning))

init_db()

# Lightweight demo session store. For production, replace with a persistent identity provider,
# password hashing (Argon2/bcrypt), HTTPS and a shared session store.
AUTH_SESSIONS = {}
SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "28800"))
DEMO_CITIZEN_ID = os.getenv("DEMO_CITIZEN_ID", "citizen@demo.gov")
DEMO_CITIZEN_PASSWORD = os.getenv("DEMO_CITIZEN_PASSWORD", "Citizen@123")
DEMO_OFFICER_ID = os.getenv("DEMO_OFFICER_ID", "officer@demo.gov")
DEMO_OFFICER_PASSWORD = os.getenv("DEMO_OFFICER_PASSWORD", "Officer@123")
DEPARTMENTS = ["Water Department", "Electricity Department", "Sanitation Department",
               "Public Works Department", "Education Department", "Health Department",
               "Grievance Redressal Officer", "General Grievance Cell"]

class LoginIn(BaseModel):
    role: str
    identifier: str
    password: str
    department: str = ""
    anonymous: bool = False

class CitizenRegisterStart(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str
    phone: str

class CitizenOtpVerify(BaseModel):
    email: str
    phone: str
    otp: str = Field(min_length=6, max_length=6)
    purpose: str = "register"

def resolve_session(authorization: str = ""):
    token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    record = AUTH_SESSIONS.get(token)
    if not record:
        return None
    if record["expires"] < datetime.utcnow().timestamp():
        AUTH_SESSIONS.pop(token, None)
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

def _otp_hash(email, phone, otp):
    return hashlib.sha256(f"{email.lower()}|{phone}|{otp}|{os.getenv('CIVICRESOLVE_OTP_PEPPER','local-civicresolve-otp')}".encode()).hexdigest()

def _provider_settings():
    return {
        "brevo_key": os.getenv("BREVO_API_KEY", "").strip(),
        "brevo_sender": os.getenv("BREVO_SENDER_EMAIL", "").strip(),
        "brevo_name": os.getenv("BREVO_SENDER_NAME", "CivicResolve").strip() or "CivicResolve",
        "fast2sms_key": os.getenv("FAST2SMS_API_KEY", "").strip(),
        "fast2sms_otp_id": os.getenv("FAST2SMS_OTP_ID", "").strip(),
        "msg91_key": os.getenv("MSG91_AUTHKEY", "").strip(),
        "msg91_otp_flow": os.getenv("MSG91_OTP_FLOW_ID", "").strip(),
        "msg91_status_flow": os.getenv("MSG91_STATUS_FLOW_ID", "").strip(),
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

def _send_fast2sms_otp(phone, otp):
    """Send the same server-generated OTP used by CivicResolve email verification."""
    cfg = _provider_settings()
    if not (cfg["fast2sms_key"] and cfg["fast2sms_otp_id"]):
        return False, "sms_not_configured"
    import httpx
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if len(digits) != 10:
        return False, "invalid_indian_mobile"
    try:
        response = httpx.post(
            "https://www.fast2sms.com/dev/otp/send",
            headers={"authorization": cfg["fast2sms_key"], "content-type": "application/json"},
            json={"mobile": digits, "otp_id": cfg["fast2sms_otp_id"],
                  "otp": str(otp), "otp_expiry": 5, "otp_length": 6},
            timeout=15.0,
        )
        data = response.json()
        if response.status_code == 200 and data.get("return") is True:
            return True, "queued"
        return False, f"provider_error_{response.status_code}"
    except Exception:
        return False, "provider_unavailable"

def _send_msg91_flow(phone, flow_id, variable_name, variable_value):
    cfg = _provider_settings()
    if not (cfg["msg91_key"] and flow_id):
        return False, "sms_not_configured"
    import httpx
    digits = re.sub(r"[^0-9]", "", phone)
    if len(digits) == 10:
        digits = "91" + digits
    elif digits.startswith("0") and len(digits) == 11:
        digits = "91" + digits[1:]
    payload = {"template_id":flow_id, "short_url":"0",
               "recipients":[{"mobiles":digits, variable_name:str(variable_value)}]}
    try:
        response = httpx.post("https://control.msg91.com/api/v5/flow",
            headers={"accept":"application/json","authkey":cfg["msg91_key"],"content-type":"application/json"},
            json=payload, timeout=15.0)
        if response.status_code == 200:
            data = response.json()
            if data.get("type") == "success" or data.get("message"):
                return True, "queued"
        return False, f"provider_error_{response.status_code}"
    except Exception:
        return False, "provider_unavailable"

def _send_otp_to_available_channels(email, phone, full_name, otp):
    cfg = _provider_settings()
    results = []
    if cfg["brevo_key"] and cfg["brevo_sender"]:
        ok, state = _send_email(email, full_name, "Your CivicResolve verification code",
            f"Hello {full_name or 'Citizen'},\\n\\nYour CivicResolve verification code is {otp}. It expires in 5 minutes. Do not share this code.")
        results.append(("email", ok, state))
    # Prefer Fast2SMS Smart OTP. It accepts our own OTP, so email and SMS
    # receive exactly the same code. Keep MSG91 as a backward-compatible fallback.
    if cfg["fast2sms_key"] and cfg["fast2sms_otp_id"]:
        ok, state = _send_fast2sms_otp(phone, otp)
        results.append(("sms", ok, state))
    elif cfg["msg91_key"] and cfg["msg91_otp_flow"]:
        ok, state = _send_msg91_flow(phone, cfg["msg91_otp_flow"], "VAR1", otp)
        results.append(("sms", ok, state))
    if not results:
        raise HTTPException(503, "OTP delivery is not configured. Configure Brevo email and/or Fast2SMS (or MSG91) in backend/.env.")
    if not any(item[1] for item in results):
        raise HTTPException(502, "OTP could not be delivered. Check provider credentials, verified sender and SMS template configuration.")
    return [item[0] for item in results if item[1]]

def _send_status_notification(citizen, grievance_id, status, department):
    cfg = _provider_settings()
    message = f"CivicResolve update: complaint {grievance_id} is now '{status}'. Department: {department or 'Not assigned'}. Track it by signing in to CivicResolve."
    delivered = []
    if cfg["brevo_key"] and cfg["brevo_sender"] and citizen["email"]:
        ok, _ = _send_email(citizen["email"], citizen["full_name"],
            f"CivicResolve complaint update: {grievance_id}", message)
        if ok: delivered.append("email")
    if cfg["msg91_key"] and cfg["msg91_status_flow"] and citizen["phone"]:
        ok, _ = _send_msg91_flow(citizen["phone"], cfg["msg91_status_flow"], "VAR1",
            f"{grievance_id}: {status}. Dept: {department or 'Not assigned'}")
        if ok: delivered.append("sms")
    return delivered

def _issue_otp(email, phone, purpose, full_name="Citizen"):
    email=email.strip().lower(); phone=re.sub(r"[^0-9+]", "", phone)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    if not re.fullmatch(r"\+?[0-9]{10,15}", phone):
        raise HTTPException(400, "Enter a valid phone number with country code if needed.")
    now=datetime.utcnow().timestamp()
    otp=f"{secrets.randbelow(1000000):06d}"
    with db() as c:
        recent=c.execute("SELECT COUNT(*) n FROM citizen_otps WHERE (email=? OR phone=?) AND created_at>?",(email,phone,now-600)).fetchone()["n"]
        if recent>=5: raise HTTPException(429,"Too many OTP requests. Try again after 10 minutes.")
        c.execute("DELETE FROM citizen_otps WHERE email=? OR phone=?",(email,phone))
    delivered = _send_otp_to_available_channels(email, phone, full_name, otp)
    with db() as c:
        c.execute("INSERT INTO citizen_otps(email,phone,otp_hash,purpose,expires_at,attempts,created_at) VALUES(?,?,?,?,?,?,?)",
                  (email,phone,_otp_hash(email,phone,otp),purpose,now+300,0,now))
    return {"ok":True,"delivery_mode":"external","delivered_to":delivered,
            "message":"Verification code sent to your configured contact channel(s). It expires in 5 minutes."}

@app.post("/api/auth/citizen/register/start")
def citizen_register_start(payload: CitizenRegisterStart):
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone)
    with db() as c:
        exists=c.execute("SELECT id FROM citizen_users WHERE lower(email)=? OR phone=?",(email,phone)).fetchone()
        if exists: raise HTTPException(409,"An account already exists with this email or phone number.")
    result=_issue_otp(email,phone,"register",payload.full_name.strip())
    with db() as c:
        c.execute("INSERT OR REPLACE INTO citizen_pending_registration(email,phone,full_name,created_at) VALUES(?,?,?,?)",(email,phone,payload.full_name.strip(),datetime.utcnow().isoformat()))
    result["full_name"]=payload.full_name.strip()
    return result

@app.post("/api/auth/citizen/verify-registration")
def citizen_verify_registration(payload: CitizenOtpVerify):
    # The full name is stored with the pending challenge in the companion table.
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone); now=datetime.utcnow().timestamp()
    with db() as c:
        challenge=c.execute("SELECT * FROM citizen_otps WHERE email=? AND phone=? AND purpose='register' ORDER BY id DESC LIMIT 1",(email,phone)).fetchone()
        if not challenge or challenge["expires_at"]<now: raise HTTPException(400,"OTP expired. Request a new OTP.")
        if challenge["attempts"]>=5: raise HTTPException(429,"OTP attempts exceeded. Request a new OTP.")
        if not hmac.compare_digest(challenge["otp_hash"],_otp_hash(email,phone,payload.otp.strip())):
            c.execute("UPDATE citizen_otps SET attempts=attempts+1 WHERE id=?",(challenge["id"],))
            raise HTTPException(400,"Incorrect OTP. Please try again.")
        pending=c.execute("SELECT full_name FROM citizen_pending_registration WHERE email=? AND phone=?",(email,phone)).fetchone()
        if not pending: raise HTTPException(400,"Registration session not found. Start again.")
        c.execute("INSERT INTO citizen_users(full_name,email,phone,email_verified,phone_verified,created_at) VALUES(?,?,?,?,?,?)",(pending["full_name"],email,phone,1,1,datetime.utcnow().isoformat()))
        citizen_id=c.execute("SELECT id FROM citizen_users WHERE email=?",(email,)).fetchone()["id"]
        c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=?",(email,phone)); c.execute("DELETE FROM citizen_pending_registration WHERE email=? AND phone=?",(email,phone))
    token=secrets.token_urlsafe(36); AUTH_SESSIONS[token]={"role":"citizen","identifier":email,"department":"","anonymous":False,"citizen_id":citizen_id,"full_name":pending["full_name"],"expires":datetime.utcnow().timestamp()+SESSION_TTL}
    return {"access_token":token,"token_type":"bearer","role":"citizen","anonymous":False,"user":{"identifier":email,"full_name":pending["full_name"],"role":"citizen"}}

@app.post("/api/auth/citizen/otp-login/start")
def citizen_otp_login_start(payload: CitizenRegisterStart):
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone)
    with db() as c:
        row=c.execute("SELECT id FROM citizen_users WHERE email=? AND phone=?",(email,phone)).fetchone()
        if not row: raise HTTPException(404,"No Citizen account found for this email and phone.")
    return _issue_otp(email,phone,"login", "Citizen")

@app.post("/api/auth/citizen/otp-login/verify")
def citizen_otp_login_verify(payload: CitizenOtpVerify):
    email=payload.email.strip().lower(); phone=re.sub(r"[^0-9+]", "", payload.phone); now=datetime.utcnow().timestamp()
    with db() as c:
        challenge=c.execute("SELECT * FROM citizen_otps WHERE email=? AND phone=? AND purpose='login' ORDER BY id DESC LIMIT 1",(email,phone)).fetchone()
        user=c.execute("SELECT * FROM citizen_users WHERE email=? AND phone=?",(email,phone)).fetchone()
        if not challenge or challenge["expires_at"]<now or not user: raise HTTPException(400,"OTP expired or account not found.")
        if challenge["attempts"]>=5: raise HTTPException(429,"OTP attempts exceeded.")
        if not hmac.compare_digest(challenge["otp_hash"],_otp_hash(email,phone,payload.otp.strip())):
            c.execute("UPDATE citizen_otps SET attempts=attempts+1 WHERE id=?",(challenge["id"],)); raise HTTPException(400,"Incorrect OTP.")
        c.execute("DELETE FROM citizen_otps WHERE email=? AND phone=?",(email,phone))
    token=secrets.token_urlsafe(36); AUTH_SESSIONS[token]={"role":"citizen","identifier":email,"department":"","anonymous":False,"citizen_id":user["id"],"full_name":user["full_name"],"expires":now+SESSION_TTL}
    return {"access_token":token,"token_type":"bearer","role":"citizen","anonymous":False,"user":{"identifier":email,"full_name":user["full_name"],"role":"citizen"}}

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
              (citizen["id"], grievance_id, message, datetime.utcnow().isoformat()))
    c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) ON CONFLICT(grievance_id) DO UPDATE SET last_status=excluded.last_status,updated_at=excluded.updated_at",
              (grievance_id, new_status, datetime.utcnow().isoformat()))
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
                c.execute("INSERT INTO citizen_notifications(citizen_id,grievance_id,message,created_at) VALUES(?,?,?,?)",(citizen_id,row["id"],f"Your grievance {row['id']} status changed from {seen['last_status']} to {row['status']}.",datetime.utcnow().isoformat()))
            c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) ON CONFLICT(grievance_id) DO UPDATE SET last_status=excluded.last_status,updated_at=excluded.updated_at",(row["id"],row["status"],datetime.utcnow().isoformat()))
        notes=c.execute("SELECT * FROM citizen_notifications WHERE citizen_id=? ORDER BY id DESC LIMIT 50",(citizen_id,)).fetchall()
        cfg = _provider_settings()
        channels = []
        if cfg["brevo_key"] and cfg["brevo_sender"]: channels.append("email")
        if cfg["msg91_key"] and cfg["msg91_status_flow"]: channels.append("SMS")
        note = ("External status notifications are configured for " + " and ".join(channels) + ".") if channels else "External email/SMS delivery is not configured yet."
        return {"grievances":[dict(r) for r in rows],"notifications":[dict(n) for n in notes],"delivery_note":note}

@app.post("/api/auth/login")
def auth_login(payload: LoginIn):
    role = payload.role.lower().strip()
    identifier = payload.identifier.strip()
    if role not in ("citizen", "officer"):
        raise HTTPException(400, "Choose Citizen or Department Officer / Supervisor.")
    if role == "citizen":
        valid = hmac.compare_digest(identifier.lower(), DEMO_CITIZEN_ID.lower()) and hmac.compare_digest(payload.password, DEMO_CITIZEN_PASSWORD)
        department = ""
    else:
        valid = hmac.compare_digest(identifier.lower(), DEMO_OFFICER_ID.lower()) and hmac.compare_digest(payload.password, DEMO_OFFICER_PASSWORD)
        department = payload.department.strip()
        if not department:
            raise HTTPException(400, "Select your department.")
        if department not in DEPARTMENTS:
            raise HTTPException(400, "Select a valid department.")
    if not valid:
        raise HTTPException(401, "Invalid login details. Please check your ID and password.")
    token = secrets.token_urlsafe(36)
    user = {"role": role, "identifier": identifier, "department": department,
            "anonymous": bool(payload.anonymous) if role == "citizen" else False,
            "expires": datetime.utcnow().timestamp() + SESSION_TTL}
    AUTH_SESSIONS[token] = user
    return {"access_token": token, "token_type": "bearer", "role": role,
            "department": department, "anonymous": user["anonymous"],
            "user": {"identifier": identifier, "role": role, "department": department}}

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
    AUTH_SESSIONS.pop(token, None)
    return {"ok": True}

class ComplaintIn(BaseModel):
    name: str = "Citizen"
    language: str = "English"
    description: str = Field(min_length=5)
    location: str = "Not specified"
    urgency: str = "Medium"
    confirmed: bool = False

class StatusIn(BaseModel):
    status: str
class DisputeIn(BaseModel):
    reason: str = "Citizen disputes the resolution"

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

@app.get("/api/health")
def health(): return {"status":"ok", "service":"CivicResolve AI"}

@app.get("/api/dashboard")
def dashboard(session=Depends(require_role("officer"))):
    with db() as c:
        rows = c.execute("SELECT * FROM grievances ORDER BY created_at DESC").fetchall()
        data = [dict(r) for r in rows]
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
            "grievances":data[:100]
        }

@app.get("/api/categories")
def categories():
    import agentic
    return [{"id":k, "name":v["name"], "department":v["dept"], "department_id":v.get("dept_id"),
             "sla_days":v["sla"], "sensitive":v["sensitive"],
             "identity_hiding":v["identity_hiding"], "auto_resolution":v["auto"]}
            for k, v in agentic.STORE.cats.items()]

@app.post("/api/grievances")
def create(payload: ComplaintIn, session=Depends(require_role("citizen"))):
    if not payload.confirmed:
        raise HTTPException(400, "Citizen confirmation is required. Review the AI draft before submitting.")
    # One pipeline for the Citizen Portal and Agent Desk: no hardcoded category bypass.
    import agentic
    draft = agentic.analyze_cached(payload.description, payload.language, payload.location)
    citizen_name = "Anonymous Citizen" if session.get("anonymous") else (session.get("full_name") or payload.name)
    result = agentic.run_pipeline(citizen_name, payload.language, payload.description,
        draft["category"]["id"], payload.location, payload.urgency, draft["extraction"]["affected"], True)
    with db() as c:
        row = c.execute("SELECT * FROM grievances WHERE id=?", (result["grievance_id"],)).fetchone()
        citizen_for_notice = None
        if session.get("citizen_id"):
            c.execute("INSERT OR REPLACE INTO citizen_grievance_links(grievance_id,citizen_id) VALUES(?,?)",(result["grievance_id"],session["citizen_id"]))
            c.execute("INSERT INTO citizen_status_seen(grievance_id,last_status,updated_at) VALUES(?,?,?) ON CONFLICT(grievance_id) DO UPDATE SET last_status=excluded.last_status,updated_at=excluded.updated_at",(result["grievance_id"],row["status"],datetime.utcnow().isoformat()))
            citizen_for_notice = c.execute("SELECT * FROM citizen_users WHERE id=?", (session["citizen_id"],)).fetchone()
            c.execute("INSERT INTO citizen_notifications(citizen_id,grievance_id,message,created_at) VALUES(?,?,?,?)",
                      (session["citizen_id"], result["grievance_id"], f"Your grievance {result['grievance_id']} was submitted. Current status: {row['status']}.", datetime.utcnow().isoformat()))
    if citizen_for_notice:
        _send_status_notification(dict(citizen_for_notice), result["grievance_id"], row["status"], row["department"])
    return {"grievance":dict(row), "message":result["message"], "status_label":result["status_label"],
            "agent_summary":result["policy_reason"], "decision":result["decision"], "trace_id":result["trace_id"]}

@app.get("/api/grievances/{gid}")
def get_one(gid: str, session=Depends(require_role("officer"))):
    with db() as c:
        row = c.execute("SELECT * FROM grievances WHERE id=?", (gid,)).fetchone()
        if not row: raise HTTPException(404, "Grievance not found")
        result = dict(row)
        import agentic
        cat = agentic.STORE.cats.get(result.get("category_id", ""), {})
        if result.get("sensitive") or cat.get("sensitive") or cat.get("identity_hiding"):
            result["name"] = "(protected citizen)"
        return result

@app.get("/api/grievances/{gid}/trace")
def trace(gid: str, session=Depends(require_role("officer"))):
    with db() as c:
        rows = c.execute("SELECT * FROM audit WHERE grievance_id=? ORDER BY id", (gid,)).fetchall()
        return [dict(r) for r in rows]

@app.post("/api/grievances/{gid}/status")
def update_status(gid: str, payload: StatusIn, x_officer_key: str = Header(default=""), authorization: str = Header(default="")):
    allowed = ["Assigned","In Progress","Resolved","Human Review","Escalated"]
    if payload.status not in allowed: raise HTTPException(400,"Invalid status")
    import agentic
    agentic.officer(x_officer_key, authorization)
    with db() as c:
        row = c.execute("SELECT * FROM grievances WHERE id=?", (gid,)).fetchone()
        if not row: raise HTTPException(404,"Not found")
        cat = agentic.STORE.cats.get(row["category_id"], {})
        protected = bool(row["sensitive"] or cat.get("sensitive") or cat.get("identity_hiding"))
        if protected and payload.status == "Resolved":
            raise HTTPException(403,"Sensitive or identity-hiding cases cannot be resolved through this generic status endpoint. Authorized human review is required.")
        previous_status = row["status"]
        c.execute("UPDATE grievances SET status=? WHERE id=?", (payload.status,gid))
        audit(c,gid,"HUMAN_OFFICER","admin-console",1.0,"STATUS_UPDATED",f"Officer changed status to {payload.status}.")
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
        if row["status"] not in ("Resolved", "Closed"):
            raise HTTPException(409, "Only a resolved grievance can be disputed and reopened.")
        c.execute("UPDATE grievances SET status='Human Review', disputed=1 WHERE id=?", (gid,))
        audit(c,gid,"CITIZEN","citizen-portal",1.0,"DISPUTE_REOPENED",payload.reason)
        delivery = _record_and_deliver_status_change(c, gid, "Human Review")
    delivered = []
    if delivery:
        delivered = _send_status_notification(delivery[0], gid, "Human Review", delivery[1])
    return {"ok":True,"message":"Dispute recorded; case reopened for human review.","notifications_sent":delivered}

@app.get("/api/insights")
def insights(session=Depends(require_role("officer"))):
    with db() as c:
        rows = c.execute("SELECT department, COUNT(*) n FROM grievances GROUP BY department").fetchall()
        return {"departments":[dict(x) for x in rows],
                "alerts":[{"type":"SLA watch","message":"Review open cases approaching their configured SLA."},
                          {"type":"Policy","message":"Sensitive cases are held for human review; automated closure is blocked."}]}


# ---- ADDITIVE: agentic layer (RAG, policy gate, Langfuse, SLA prediction, tools). Nothing above was changed. ----
import agentic
agentic.install(app)

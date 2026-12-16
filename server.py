import os, sqlite3
from pathlib import Path
from functools import wraps
from flask import Flask, request, jsonify, send_from_directory, session
BASE=Path(__file__).resolve().parent
DB=Path(os.environ.get("DATABASE_PATH", BASE/"database.db"))
ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD","")
app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY") or os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Lax",SESSION_COOKIE_SECURE=True)
def conn():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS players(user_id TEXT PRIMARY KEY,balance INTEGER NOT NULL DEFAULT 1000,created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        c.execute("CREATE TABLE IF NOT EXISTS admin_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT,delta INTEGER,reason TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        c.execute("CREATE TABLE IF NOT EXISTS game_status(id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER NOT NULL DEFAULT 1)")
        c.execute("INSERT OR IGNORE INTO game_status(id,enabled) VALUES(1,1)")
        c.commit()
def admin(fn):
    @wraps(fn)
    def w(*a,**k):
        if not session.get("admin"): return jsonify(error="Unauthorized"),401
        return fn(*a,**k)
    return w
@app.get("/")
def home(): return send_from_directory(BASE,"index.html")
@app.get("/admin")
def admin_page(): return send_from_directory(BASE,"admin.html")
@app.get("/health")
def health(): return jsonify(ok=True)
@app.post("/api/player")
def player_create():
    d=request.get_json(silent=True) or {}; uid=str(d.get("user_id","")).strip()
    if not uid or len(uid)>128:return jsonify(error="Invalid user_id"),400
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO players(user_id) VALUES(?)",(uid,))
        r=c.execute("SELECT user_id,balance FROM players WHERE user_id=?",(uid,)).fetchone();c.commit()
    return jsonify(user_id=r["user_id"],balance=r["balance"])
@app.get("/api/player/<uid>")
def player_get(uid):
    with conn() as c:r=c.execute("SELECT user_id,balance FROM players WHERE user_id=?",(uid,)).fetchone()
    if not r:return jsonify(error="Not found"),404
    return jsonify(user_id=r["user_id"],balance=r["balance"])
@app.post("/api/admin/login")
def login():
    if not ADMIN_PASSWORD:return jsonify(error="Set ADMIN_PASSWORD in Render Environment first"),503
    d=request.get_json(silent=True) or {}
    if str(d.get("password","")) != ADMIN_PASSWORD:return jsonify(error="Incorrect password"),401
    session.clear();session["admin"]=True
    return jsonify(ok=True)
@app.post("/api/admin/logout")
@admin
def logout():session.clear();return jsonify(ok=True)
@app.get("/api/admin/summary")
@admin
def summary():
    with conn() as c:
        n=c.execute("SELECT COUNT(*) n FROM players").fetchone()["n"]
        p=c.execute("SELECT COALESCE(SUM(balance),0) n FROM players").fetchone()["n"]
        g=c.execute("SELECT enabled FROM game_status WHERE id=1").fetchone()["enabled"]
    return jsonify(users=n,total_points=p,game_enabled=bool(g))
@app.get("/api/admin/users")
@admin
def users():
    q=request.args.get("q","")[:128]
    with conn() as c:
        rows=c.execute("SELECT user_id,balance,updated_at FROM players WHERE user_id LIKE ? ORDER BY updated_at DESC LIMIT 100",(f"%{q}%",)).fetchall()
    return jsonify(users=[dict(x) for x in rows])
@app.post("/api/admin/points")
@admin
def points():
    d=request.get_json(silent=True) or {};uid=str(d.get("user_id","")).strip();delta=d.get("delta");reason=str(d.get("reason","")).strip()[:200]
    if not uid or isinstance(delta,bool) or not isinstance(delta,int) or abs(delta)>100000 or not reason:return jsonify(error="Invalid user, amount, or reason"),400
    with conn() as c:
        r=c.execute("SELECT balance FROM players WHERE user_id=?",(uid,)).fetchone()
        if not r:return jsonify(error="User not found"),404
        value=r["balance"]+delta
        if value<0:return jsonify(error="Points cannot be negative"),400
        c.execute("UPDATE players SET balance=?,updated_at=CURRENT_TIMESTAMP WHERE user_id=?",(value,uid))
        c.execute("INSERT INTO admin_logs(user_id,delta,reason) VALUES(?,?,?)",(uid,delta,reason));c.commit()
    return jsonify(ok=True,balance=value)
@app.get("/api/admin/logs")
@admin
def logs():
    with conn() as c:r=c.execute("SELECT user_id,delta,reason,created_at FROM admin_logs ORDER BY id DESC LIMIT 100").fetchall()
    return jsonify(logs=[dict(x) for x in r])
@app.post("/api/admin/game-status")
@admin
def game_status():
    enabled=(request.get_json(silent=True) or {}).get("enabled")
    if not isinstance(enabled,bool):return jsonify(error="enabled must be boolean"),400
    with conn() as c:c.execute("UPDATE game_status SET enabled=? WHERE id=1",(int(enabled),));c.commit()
    return jsonify(ok=True,game_enabled=enabled)
init()
if __name__=="__main__":app.run(host="0.0.0.0",port=int(os.environ.get("PORT","10000")))

from flask import Flask, request, jsonify
import sqlite3, threading, os

app = Flask(__name__)
DB = "neuon_users.db"
START_BALANCE = 1.0
lock = threading.Lock()

def db():
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c

def init():
    with lock, db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS players (
            uid INTEGER PRIMARY KEY,
            balance REAL NOT NULL DEFAULT 1.0)""")

def get_or_create(uid):
    with lock, db() as c:
        row = c.execute("SELECT balance FROM players WHERE uid=?", (uid,)).fetchone()
        if row is None:
            c.execute("INSERT INTO players (uid, balance) VALUES (?, ?)", (uid, START_BALANCE))
            return START_BALANCE
        return row["balance"]

@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp

@app.route("/api/balance")
def balance():
    uid = int(request.args.get("uid", 0))
    return jsonify(balance=get_or_create(uid))

@app.route("/api/change", methods=["POST"])
def change():
    # body: {"uid": 123, "amount": -10.5}  (منفی = برد/باخت، مثبت = اضافه)
    data = request.get_json(force=True)
    uid = int(data["uid"])
    amount = float(data["amount"])
    get_or_create(uid)
    with lock, db() as c:
        c.execute("UPDATE players SET balance = ROUND(balance + ?, 2) WHERE uid=?", (amount, uid))
        bal = c.execute("SELECT balance FROM players WHERE uid=?", (uid,)).fetchone()["balance"]
    return jsonify(balance=bal)

if __name__ == "__main__":
    init()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

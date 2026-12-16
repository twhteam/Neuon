import os
import sqlite3
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DATABASE_PATH", BASE_DIR / "database.db"))

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")

def connect_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS players (
                user_id TEXT PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 1000
            )
        """)
        conn.commit()

@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")

@app.get("/health")
def health():
    return jsonify(ok=True)

@app.post("/api/player")
def get_or_create_player():
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    if not user_id or len(user_id) > 128:
        return jsonify(error="user_id is required"), 400

    with connect_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO players (user_id, balance) VALUES (?, 1000)",
            (user_id,)
        )
        row = conn.execute(
            "SELECT user_id, balance FROM players WHERE user_id = ?",
            (user_id,)
        ).fetchone()
        conn.commit()

    return jsonify(user_id=row["user_id"], balance=row["balance"])

@app.get("/api/player/<user_id>")
def get_player(user_id):
    if not user_id or len(user_id) > 128:
        return jsonify(error="invalid user_id"), 400
    with connect_db() as conn:
        row = conn.execute(
            "SELECT user_id, balance FROM players WHERE user_id = ?",
            (user_id,)
        ).fetchone()
    if row is None:
        return jsonify(error="player not found"), 404
    return jsonify(user_id=row["user_id"], balance=row["balance"])

@app.post("/api/balance")
def update_balance():
    """Update a virtual-game balance by a signed integer delta.
    This endpoint is a starter interface; production game actions must
    validate each game result server-side before changing balances.
    """
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    delta = data.get("delta")

    if not user_id or len(user_id) > 128:
        return jsonify(error="user_id is required"), 400
    if isinstance(delta, bool) or not isinstance(delta, int):
        return jsonify(error="delta must be an integer"), 400
    if abs(delta) > 100000:
        return jsonify(error="delta is too large"), 400

    with connect_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO players (user_id, balance) VALUES (?, 1000)",
            (user_id,)
        )
        row = conn.execute(
            "SELECT balance FROM players WHERE user_id = ?",
            (user_id,)
        ).fetchone()
        new_balance = row["balance"] + delta
        if new_balance < 0:
            return jsonify(error="insufficient balance"), 400
        conn.execute(
            "UPDATE players SET balance = ? WHERE user_id = ?",
            (new_balance, user_id)
        )
        conn.commit()

    return jsonify(user_id=user_id, balance=new_balance)

@app.errorhandler(404)
def not_found(_error):
    return jsonify(error="not found"), 404

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)

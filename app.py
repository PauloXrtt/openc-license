# Python HTTP server for license validation
# Uses SQLite for persistence across deploys on Render.com
import json
import os
import sqlite3
import urllib.parse
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

DB_FILE = Path(__file__).parent / "licenses.db"


def get_db():
    conn = sqlite3.connect(str(DB_FILE))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clients (
            hwid TEXT PRIMARY KEY,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            expires_at TEXT,
            duration_minutes INTEGER,
            active INTEGER DEFAULT 1,
            revoked INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.strip("/").split("?")[0]

        if path.startswith("check/"):
            hwid = path[6:]
            now = datetime.utcnow()
            conn = get_db()
            cur = conn.execute("SELECT * FROM clients WHERE hwid = ?", (hwid,))
            row = cur.fetchone()
            conn.close()

            if row:
                if row["revoked"]:
                    resp = {"ok": False, "reason": "Licenca revogada"}
                elif row["expires_at"] is None:
                    resp = {"ok": True, "expires": "nunca"}
                else:
                    exp = datetime.fromisoformat(row["expires_at"])
                    remaining = exp - now
                    if remaining.total_seconds() > 0:
                        d = int(remaining.days)
                        h = int(remaining.seconds // 3600)
                        m = int(remaining.seconds % 3600 // 60)
                        resp = {"ok": True, "expires": row["expires_at"], "remaining": f"{d}d {h}h {m}m"}
                    else:
                        resp = {"ok": False, "reason": "Expirado"}
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(resp).encode())
            else:
                self.send_response(403)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "reason": "HWID nao autorizado"}).encode())

        elif path == "all":
            conn = get_db()
            rows = conn.execute("SELECT * FROM clients ORDER BY created_at DESC").fetchall()
            conn.close()
            clients = []
            for row in rows:
                clients.append(dict(row))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(clients).encode())

        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "running", "version": "2.0"}).encode())

    def do_POST(self):
        path = self.path.strip("/").split("?")[0]
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw) if raw else {}

        if path == "add":
            hwid = data.get("hwid", "")
            if not hwid:
                self.send_response(400)
                self.end_headers()
                return

            conn = get_db()

            # Check if exists
            cur = conn.execute("SELECT hwid FROM clients WHERE hwid = ?", (hwid,))
            if cur.fetchone():
                # Update existing
                expires_at = data.get("expires_at", None)
                duration_minutes = data.get("duration_minutes", None)
                conn.execute(
                    "UPDATE clients SET expires_at = ?, duration_minutes = ?, revoked = 0, active = 1 WHERE hwid = ?",
                    (expires_at, duration_minutes, hwid),
                )
                conn.commit()
                conn.close()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "action": "updated"}).encode())
            else:
                # Insert new
                expires_at = data.get("expires_at", None)
                duration_minutes = data.get("duration_minutes", None)
                created_at = datetime.utcnow().isoformat()
                conn.execute(
                    "INSERT INTO clients (hwid, created_at, expires_at, duration_minutes, active, revoked) VALUES (?, ?, ?, ?, 1, 0)",
                    (hwid, created_at, expires_at, duration_minutes),
                )
                conn.commit()
                conn.close()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "action": "created"}).encode())

        elif path == "revoke":
            hwid = data.get("hwid", "")
            if hwid:
                conn = get_db()
                conn.execute("UPDATE clients SET revoked = 1, active = 0 WHERE hwid = ?", (hwid,))
                conn.commit()
                conn.close()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode())
            else:
                self.send_response(400)
                self.end_headers()

        else:
            self.send_response(404)
            self.end_headers()

    def do_DELETE(self):
        path = self.path.strip("/").split("?")[0]
        if path.startswith("delete/"):
            hwid = path[7:]
            conn = get_db()
            conn.execute("DELETE FROM clients WHERE hwid = ?", (hwid,))
            conn.commit()
            conn.close()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


init_db()
print("SQLite tables ready.")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"License server running on port {port}")
    server.serve_forever()

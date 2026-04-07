# Python HTTP server for license validation
# Used by Render.com deployment
import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

LICENSE_FILE = Path(__file__).parent / "licenses.json"


def load_licenses() -> dict:
    if LICENSE_FILE.exists():
        return json.loads(LICENSE_FILE.read_text("utf-8"))
    return {"clients": []}


def save_licenses(data: dict):
    LICENSE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.strip("/")
        if path.startswith("check/"):
            hwid = path[6:]
            data = load_licenses()
            for u in data["clients"]:
                if u["hwid"] == hwid:
                    if u.get("revoked", False):
                        resp = {"ok": False, "reason": "Licenca revoked"}
                    elif u.get("expires_at", None) is None:
                        resp = {"ok": True, "expires": "never"}
                    else:
                        from datetime import datetime
                        exp = datetime.fromisoformat(u["expires_at"])
                        remaining = exp - datetime.now()
                        if remaining.total_seconds() > 0:
                            d = int(remaining.days)
                            h = int(remaining.seconds // 3600)
                            m = int(remaining.seconds % 3600 // 60)
                            resp = {"ok": True, "expires": u["expires_at"], "remaining": f"{d}d {h}h {m}m"}
                        else:
                            resp = {"ok": False, "reason": "Expirado"}
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps(resp).encode())
                    return
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": False, "reason": "HWID nao autorizado"}).encode())
        elif path == "all":
            data = load_licenses()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(data.get("clients", [])).encode())
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "running", "version": "1.0"}).encode())

    def do_DELETE(self):
        path = self.path.strip("/")
        if path.startswith("delete/"):
            hwid = path[7:]
            data = load_licenses()
            new_clients = [c for c in data["clients"] if c["hwid"] != hwid]
            data["clients"] = new_clients
            save_licenses(data)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        path = self.path.strip("/")

        # Add license
        if path == "add":
            length = int(self.headers.get("Content-Length", 0))
            if length:
                raw = self.rfile.read(length)
                data = json.loads(raw)
                hwid = data.get("hwid", "")
                expires_at = data.get("expires_at", None)
                if hwid:
                    licenses = load_licenses()
                    for c in licenses["clients"]:
                        if c["hwid"] == hwid:
                            self.send_response(409)
                            self.send_header("Content-Type", "application/json")
                            self.end_headers()
                            self.wfile.write(json.dumps({"error": "HWID ja existe"}).encode())
                            return
                    new_client = {"hwid": hwid, "active": True}
                    if expires_at:
                        new_client["expires_at"] = expires_at
                    licenses["clients"].append(new_client)
                    save_licenses(licenses)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"ok": True}).encode())
                    return
            self.send_response(400)
            self.end_headers()

        # Revoke license
        elif path == "revoke":
            length = int(self.headers.get("Content-Length", 0))
            if length:
                raw = self.rfile.read(length)
                data = json.loads(raw)
                hwid = data.get("hwid", "")
                if hwid:
                    licenses = load_licenses()
                    for c in licenses["clients"]:
                        if c["hwid"] == hwid:
                            c["active"] = False
                            c["revoked"] = True
                            save_licenses(licenses)
                            self.send_response(200)
                            self.send_header("Content-Type", "application/json")
                            self.end_headers()
                            self.wfile.write(json.dumps({"ok": True}).encode())
                            return
            self.send_response(400)
            self.end_headers()

        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"License server running on port {port}")
    server.serve_forever()

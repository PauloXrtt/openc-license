"""
Admin CLI - Gerencia licencas no servidor Render.
Usa a API do servidor para adicionar/revogar/listar.

Uso:
  python admin.py add  <HWID>            - adiciona licenca
  python admin.py revoke <HWID>          - revoga licenca
  python admin.py list                   - lista todas
  python admin.py edit <HWID> <dias>     - edita prazo
"""
import json
import sys
import urllib.request
import urllib.error

BASE_URL = "REPLACE_WITH_RENDER_URL"  # <-- troque depois do deploy


def api_post(path, data):
    url = BASE_URL + "/" + path
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except urlopen.error as e:
        try:
            detail = json.loads(e.read().decode())
        except Exception:
            detail = str(e)
        print(f"ERRO: {detail}")
        return None


def api_get_hwid(hwid):
    """Check license status via GET /check/<hwid>."""
    url = f"{BASE_URL}/check/{hwid}"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return {"ok": False, "reason": "HWID nao registrado"}
        return {"ok": False, "reason": str(e)}
    except Exception as e:
        return {"ok": False, "reason": str(e)}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso:")
        print("  python admin.py add      <HWID>")
        print("  python admin.py revoke   <HWID>")
        print("  python admin.py check    <HWID>")
        print("  python admin.py edit     <HWID> <num> <minutos|horas|dias|semanas|meses>")
        sys.exit(1)

    cmd = sys.argv[1].lower()

    if cmd == "add":
        hwid = sys.argv[2]
        expires_at = None
        r = api_post("add", {"hwid": hwid})
        if r:
            print(f"Licenca adicionada para: {hwid}")

    elif cmd == "revoke":
        hwid = sys.argv[2]
        r = api_post("revoke", {"hwid": hwid})
        if r:
            print(f"Licenca revogada para: {hwid}")

    elif cmd == "check":
        hwid = sys.argv[2]
        r = api_get_hwid(hwid)
        status = "ATIVO" if r.get("ok") else f"NEGADO: {r.get('reason', '?')}"
        print(f"Status: {status}")

    elif cmd == "edit":
        hwid = sys.argv[2]
        val = int(sys.argv[3])
        unit = sys.argv[4]
        from datetime import datetime, timedelta
        if unit == "minutos":
            exp = datetime.now() + timedelta(minutes=val)
        elif unit == "horas":
            exp = datetime.now() + timedelta(hours=val)
        elif unit == "dias":
            exp = datetime.now() + timedelta(days=val)
        elif unit == "semanas":
            exp = datetime.now() + timedelta(weeks=val)
        elif unit == "meses":
            exp = datetime.now() + timedelta(days=val * 30)

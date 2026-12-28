"""Manutenção local da Fase 03. Nunca enviar senhas em argumentos ou logs."""
import base64
import json
import os
import secrets
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib import request, error
from zoneinfo import ZoneInfo
from monitor import HOST, Zabbix, client, grafana, wait_for

journal = Path(".rotate")
zone = ZoneInfo("America/Sao_Paulo")


def recovery(values):
    z = Zabbix()
    z.login(values["ZBX_PASSWORD"])
    try:
        host, = z.call("host.get", filter={"host": HOST})
        t, = z.call("trigger.get", hostids=[host["hostid"]],
                    filter={"description": "HTTP Nginx indisponível", "status": 0})
        if t["value"] != "0" or t["state"] != "0":
            raise RuntimeError("Trigger HTTP fora de OK")
        events = z.call("event.get", source=0, object=0, objectids=[t["triggerid"]],
                        value=1, sortfield="eventid", sortorder="DESC")
        def when(e):
            return datetime.fromtimestamp(int(e["clock"]), zone)
        matches = [e for e in events if when(e).strftime("%H:%M:%S") == "23:33:13"
                   and e["name"] == "HTTP Nginx indisponível ou sem coleta"]
        if len(matches) != 1:
            raise RuntimeError("Trigger OK, evento 003 não identificado de forma única")
        event = matches[0]
        if not int(event["r_eventid"]):
            raise RuntimeError("Evento 003 sem recuperação vinculada")
        end, = z.call("event.get", eventids=[event["r_eventid"]], source=0, object=0)
        if end["value"] != "0" or end["objectid"] != t["triggerid"] or when(end) < when(event):
            raise RuntimeError("Recuperação inconsistente")
        evidence = (f"HTTP OK · evento {int(event['eventid'])} em {when(event).isoformat()}"
                    f" · recuperação {int(end['eventid'])} em {when(end).isoformat()}")
        print(evidence)
        return evidence
    finally:
        z.call("user.logout")


class GrafanaError(RuntimeError):
    def __init__(self, req, path, exc):
        self.code = exc.code
        # Somente mensagens conhecidas. Nunca propagar corpo, cabeçalhos ou parâmetros.
        allowed = {"You cannot logout yourself", "Invalid username or password",
                   "Invalid username or password.", "Invalid old password",
                   "Old password is incorrect", "bad request data", "id is invalid",
                   "Unauthorized", "Access denied", "Not found"}
        detail = "resposta omitida"
        try:
            message = json.loads(exc.read(8192)).get("message")
            if message in allowed:
                detail = message
        except (ValueError, AttributeError, TypeError, OSError):
            pass
        super().__init__(f"Grafana {req.get_method()} /api/{path} HTTP {exc.code} ({detail})")


def gf(password, path, data=None, method=None):
    token = base64.b64encode(("admin:"+password).encode()).decode()
    req = request.Request("http://127.0.0.1:3000/api/"+path,
                          None if data is None else json.dumps(data).encode(),
                          {"Authorization": "Basic "+token, "Content-Type": "application/json"},
                          method=method)
    try:
        with client.open(req, timeout=30) as response:
            return json.loads(response.read() or b"{}")
    except error.HTTPError as exc:
        raise GrafanaError(req, path, exc) from None


def rotate_grafana(old, new):
    password = new["GF_PASSWORD"]
    try:
        user = gf(password, "user")
    except GrafanaError as exc:
        if exc.code != 401:
            raise
        current = old["GF_PASSWORD"]
        gf(current, "user/password", dict(oldPassword=current, newPassword=password, confirmNew=password), "PUT")
        user = gf(password, "user")
    if user.get("login") != "admin" or not user.get("isGrafanaAdmin"):
        raise RuntimeError("Conta administrativa inesperada")
    for session in gf(password, "user/auth-tokens"):
        gf(password, "user/revoke-auth-token", {"authTokenId": int(session["id"])})
    if gf(password, "user/auth-tokens"):
        raise RuntimeError("Ainda há sessões ativas")
    gf(password, "admin/encryption/rotate-data-keys", {})


def save(path, content):
    temp = Path(".rotate-"+secrets.token_hex(8))
    with open(temp, "x", opener=lambda p, f: os.open(p, f, 0o600)) as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def rotate(old, compose, keys, check_ports):
    def run(*args, data=None):
        subprocess.run([*compose, *args], input=data, text=True, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if journal.is_symlink() or (journal.exists() and journal.stat().st_mode & 0o077):
        raise RuntimeError("Verifique permissões de .rotate")
    if journal.exists():
        state = json.loads(journal.read_text())
    else:
        check_ports(True)
        if set(old) != set(keys):
            raise RuntimeError("Campos inesperados em .env")
        run("config", "--quiet")
        run("exec", "-T", "postgres", "psql", "-U", "postgres", "-c", "SELECT 1")
        if [s["uid"] for s in gf(old["GF_PASSWORD"], "datasources")] != ["infralab-zbx"]:
            raise RuntimeError("Há fontes fora do provisionamento. Revisar antes de trocar GF_KEY.")
        if any(c["type"] != "email" or c.get("settings", {}).get("password")
               for c in gf(old["GF_PASSWORD"], "v1/provisioning/contact-points")):
            raise RuntimeError("Verifique integrações de alerta antes de trocar GF_KEY")
        z = Zabbix()
        z.login(old["ZBX_PASSWORD"])
        z.call("user.logout")
        state = {"step": 0, "previous_key": old["GF_KEY"], "new": {key: "Aa9!"+secrets.token_hex(24) for key in keys}}
        save(journal, json.dumps(state))
    new = state["new"]

    def advance(step):
        state["step"] = step
        save(journal, json.dumps(state))

    try:
        if state["step"] == 0:
            check_ports(True)
            z = Zabbix()
            try:
                z.login(old["ZBX_PASSWORD"])
            except RuntimeError:
                z.login(new["ZBX_PASSWORD"])
                z.call("user.logout")
            else:
                for name, key in [("grafana", "READER_PASSWORD"), ("Admin", "ZBX_PASSWORD")]:
                    user, = z.call("user.get", filter={"username": name})
                    extra = {"current_passwd": old[key]} if name == "Admin" else {}
                    z.call("user.update", userid=user["userid"], passwd=new[key], **extra)
            z = Zabbix()
            z.login(new["ZBX_PASSWORD"])
            z.call("user.logout")
            advance(1)
        if state["step"] == 1:
            check_ports(True)
            if (state.get("previous_key") != old["GF_KEY"] or set(new) != set(keys)
                    or any(old[k] == new[k] or not re.fullmatch(r"Aa9![0-9a-f]{48}", new[k])
                           for k in keys)):
                raise RuntimeError("Estado de rotação inconsistente")
            rotate_grafana(old, new)
            advance(2)
        if state["step"] == 2:
            run("stop", "grafana", "web", "server")
            # Senhas geradas em alfabeto restrito. SQL apenas pela entrada padrão.
            sql = "BEGIN;\n"
            for role, key in [("zabbix", "DB_PASSWORD"), ("postgres", "PG_ADMIN")]:
                if not re.fullmatch(r"Aa9![0-9a-f]{48}", new[key]):
                    raise RuntimeError("Formato inesperado")
                sql += f"ALTER ROLE {role} PASSWORD '{new[key]}';\n"
            run("exec", "-T", "postgres", "psql", "-X", "-v", "ON_ERROR_STOP=1",
                "-U", "postgres", data=sql+"COMMIT;\n")
            advance(3)
        if state["step"] == 3:
            save(Path(".env"), "".join(f"{k}={new[k]}\n" for k in keys))
            os.environ.update(new)
        if state["step"] in (3, 4):
            run("up", "-d", "--wait", "--wait-timeout", "240")
            advance(4)
        check_ports(True)
        for role, name in [("postgres", "POSTGRES_PASSWORD"), ("zabbix", "APP_PASSWORD")]:
            run("exec", "-T", "postgres", "sh", "-ec",
                f'PGPASSWORD="${name}" psql -h 127.0.0.1 -U {role} -d {role} -c "SELECT 1"')
        start = int(time.time())+1
        z = Zabbix()
        z.login(new["ZBX_PASSWORD"])
        try:
            wait_for(lambda: z.verify(start, 1), 150)
        finally:
            z.call("user.logout")
        grafana(new["GF_PASSWORD"], colors=True)
        grafana(new["GF_PASSWORD"], since=start)
        journal.unlink()
        print("Rotação concluída. PostgreSQL, Zabbix e painéis com amostras novas validados.")
    except Exception as exc:
        reason = str(exc) if isinstance(exc, GrafanaError) else type(exc).__name__
        if isinstance(exc, error.HTTPError):
            reason += f" HTTP {exc.code}"
        raise RuntimeError(f"Rotação pendente na etapa {state['step']} ({reason}). Preserve .rotate e .env e retome com ./lab finish.") from None

"""Consulta somente eventos de trigger do host InfraLab. Um escritor por estado."""
import fcntl
import json
import os
import sqlite3
import time
from pathlib import Path
from urllib import request, error

STATE = Path("/state")
HOST = "InfraLab-servicos"
ZBX = "http://web:8080/api_jsonrpc.php"
GLPI = "http://glpi/apirest.php/"


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = request.build_opener(request.ProxyHandler({}), NoRedirect())


class Failure(Exception):
    pass


def http(url, headers, payload=None):
    req = request.Request(url, None if payload is None else json.dumps(payload).encode(),
                          {"Content-Type": "application/json", **headers})
    try:
        with client.open(req, timeout=12) as res:
            return json.loads(res.read() or b"null")
    except error.HTTPError as e:
        raise Failure(f"{req.get_method()} {url.split('?')[0]} HTTP {e.code}") from None


class API:
    def __init__(self, config):
        self.config = config
        self.headers = {"App-Token": config["app"]}
        self.token = None

    def z(self, method, **params):
        body = dict(jsonrpc="2.0", id=1, method=method, params=[] if method == "user.logout" else params)
        if self.token:
            body["auth"] = self.token
        result = http(ZBX, {}, body)
        if "error" in result:
            err = result["error"]
            reason = " · permissão negada" if "no permissions" in str(err.get("data", "")).lower() else ""
            raise Failure("Zabbix "+method+" "+str(int(err["code"]))+reason)
        return result["result"]

    def glpi(self, path, data=None):
        return http(GLPI+path, self.headers, None if data is None else {"input": data})

    def rows(self, path):
        offset = 0
        while True:
            page = self.glpi(f"{path}?range={offset}-{offset+99}&sort=id&order=ASC")
            if not page:
                return
            if not isinstance(page, list):
                raise Failure("Resposta inesperada em "+path)
            yield from page
            if len(page) < 100:
                return
            offset += len(page)

    def sync(self, db):
        self.token = self.z("user.login", username="infralab-glpi", password=self.config["zabbix"])
        try:
            hosts = self.z("host.get", filter={"host": HOST}, output=["hostid"])
            if len(hosts) != 1:
                raise Failure("Host sem permissão ou ausente")
            info = http(GLPI+"initSession", {**self.headers, "Authorization": "user_token "+self.config["user"]})
            self.headers["Session-Token"] = info["session_token"]
            try:
                session = self.glpi("getActiveProfile")["active_profile"]
                if session["name"] != "InfraLab chamados":
                    raise Failure("Perfil GLPI inesperado")
                self.glpi("Ticket?range=0-0")
                self.poll(db, hosts[0]["hostid"])
            finally:
                self.cleanup("GLPI killSession", self.glpi, "killSession")
                self.headers.pop("Session-Token", None)
        finally:
            self.cleanup("Zabbix user.logout", self.z, "user.logout")
            self.token = None

    @staticmethod
    def cleanup(label, call, method):
        # Uma exceção de encerramento não deve substituir o erro do processamento.
        try:
            if call(method) is False:
                raise Failure("encerramento recusado")
        except Exception as exc:
            detail = str(exc) if isinstance(exc, Failure) else type(exc).__name__
            print("Aviso de encerramento", label, detail, flush=True)

    def poll(self, db, host):
        # A margem cobre eventos gravados após a última consulta.
        start = int(time.time())
        cursor = db.execute("SELECT stamp FROM cursor").fetchone()
        since = max(self.config["since"], cursor[0]-120 if cursor else 0)
        args = dict(source=0, object=0, hostids=[host], value=1, sortfield="eventid",
                    sortorder="ASC", output=["eventid", "r_eventid", "name", "clock", "severity"])
        events = self.z("event.get", **args, time_from=since, time_till=start)
        pending = [str(r[0]) for r in db.execute("SELECT event FROM tickets WHERE recovery IS NULL")]
        for i in range(0, len(pending), 100):
            events.extend(self.z("event.get", **args, eventids=pending[i:i+100]))
        unique = {e["eventid"]: e for e in events}
        errors = []
        for event in unique.values():
            try:
                self.process(db, event)
            except Exception as exc:
                # Uma pendência em um chamado não impede a abertura dos demais.
                reason = str(exc) if isinstance(exc, Failure) else type(exc).__name__
                errors.append(f"evento {int(event['eventid'])}: {reason}")
        if errors:
            raise Failure(" | ".join(errors[:4]))
        with db:
            db.execute("DELETE FROM cursor")
            db.execute("INSERT INTO cursor VALUES (?)", (start,))

    def process(self, db, event):
        eid = int(event["eventid"])
        rid = int(event["r_eventid"])
        row = db.execute("SELECT ticket,recovery FROM tickets WHERE event=?", (eid,)).fetchone()
        if row and row[1] is not None:
            return
        if not row:
            tag = f"[InfraLab ZBX-{eid}]"
            found = [int(t["id"]) for t in self.rows("Ticket") if t["name"].startswith(tag)]
            if len(found) > 1:
                raise Failure("Revisar chamados duplicados "+tag)
            if found:
                ticket = found[0]
            else:
                stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(int(event["clock"])))
                ticket = int(self.glpi("Ticket", dict(name=f"{tag} {event['name']}"[:250],
                    content=f"Laboratório {HOST}. Problema {eid} em {stamp}. Severidade Zabbix {int(event['severity'])}.",
                    type=1, entities_id=0, _users_id_requester=self.config["uid"]))["id"])
            with db:
                db.execute("INSERT INTO tickets(event,ticket) VALUES (?,?)", (eid,ticket))
            print(f"Evento {eid} → chamado {ticket}")
        else:
            ticket = row[0]
        if not rid:
            return
        marker = f"[InfraLab OK-{rid} ZBX-{eid}]"
        if not any(marker in f["content"] for f in self.rows(f"Ticket/{ticket}/ITILFollowup")):
            if int(self.glpi(f"Ticket/{ticket}")["status"]) == 6:
                raise Failure(f"Chamado {ticket} já encerrado. Revisar manualmente.")
            end, = self.z("event.get", eventids=[str(rid)], source=0, object=0, value=0, output=["clock"])
            stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(int(end["clock"])))
            response = self.glpi("ITILFollowup", dict(itemtype="Ticket", items_id=ticket,
                is_private=0, content=f"{marker} Recuperação detectada em {stamp}. Revisar antes de encerrar."))
            if not response.get("id"):
                raise Failure("Acompanhamento não confirmado")
        with db:
            db.execute("UPDATE tickets SET recovery=? WHERE event=?", (rid,eid))
        print(f"Recuperação {rid} → acompanhamento no chamado {ticket}")


def schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS tickets(event INTEGER PRIMARY KEY,ticket INTEGER UNIQUE NOT NULL,recovery INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS cursor(stamp INTEGER)")


def cycle(api, db, marker):
    try:
        api.sync(db)
        marker.touch()
    except Exception:
        marker.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    os.umask(0o077)
    lock = open(STATE/"lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    config = json.loads((STATE/"config.json").read_text())
    db = sqlite3.connect(STATE/"events.sqlite")
    schema(db)
    (STATE/"ok").unlink(missing_ok=True)
    while True:
        try:
            cycle(API(config), db, STATE/"ok")
            print("Sincronização concluída")
        except Exception as exc:
            print("Falha na sincronização", str(exc) if isinstance(exc, Failure) else type(exc).__name__)
        time.sleep(60)

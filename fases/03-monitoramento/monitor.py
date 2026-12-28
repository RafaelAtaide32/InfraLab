import base64
import json
import time
from urllib import request

GROUP = "InfraLab"
HOST = "InfraLab-servicos"
DS = {"type": "alexanderzobnin-zabbix-datasource", "uid": "infralab-zbx"}
SERVICES = {"http": "HTTP Nginx", "dns": "DNS CoreDNS"}
FIELDS = {"ok": "Disponibilidade", "ms": "Tempo de resposta"}
client = request.build_opener(request.ProxyHandler({}))


def api(url, data=None, headers=None):
    req = request.Request(url, None if data is None else json.dumps(data).encode(),
                          {"Content-Type": "application/json", **(headers or {})})
    with client.open(req, timeout=10) as response:
        return json.load(response)


def wait_for(check, seconds=180):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return check()
        except (OSError, ValueError, RuntimeError) as exc:
            if time.monotonic() >= deadline:
                raise
            print("Aguardando", exc, flush=True)
            time.sleep(5)


class Zabbix:
    token = None

    def call(self, method, **params):
        body = dict(jsonrpc="2.0", id=1, method=method, params=params)
        if self.token:
            body["auth"] = self.token
        reply = api("http://127.0.0.1:8081/api_jsonrpc.php", body)
        if "error" in reply:
            raise RuntimeError(method, reply["error"]["data"])
        return reply["result"]

    def login(self, password, bootstrap=False):
        version = wait_for(lambda: self.call("apiinfo.version"))
        if version != "7.0.32":
            raise RuntimeError("Versão Zabbix inesperada", version)
        try:
            self.token = self.call("user.login", username="Admin", password=password)
        except RuntimeError:
            if not bootstrap:
                raise
            self.token = self.call("user.login", username="Admin", password="zabbix")
            uid = self.call("user.get", filter={"username": "Admin"})[0]["userid"]
            self.call("user.update", userid=uid, current_passwd="zabbix", passwd=password)
            self.token = None
            self.token = self.call("user.login", username="Admin", password=password)

    def ensure(self, entity, key, **values):
        rows = self.call(entity + ".get", filter={key: values[key]})
        field = {"hostgroup": "groupid", "usergroup": "usrgrpid"}.get(entity, entity+"id")
        if rows:
            return rows[0][field]
        return self.call(entity+".create", **values)[field+"s"][0]

    def verify(self, since, http):
        host = self.call("host.get", filter={"host": HOST, "status": 0})[0]
        ids = [host["hostid"]]
        items = {i["key_"]: i["itemid"] for i in self.call("item.get", hostids=ids)}
        triggers = {t["description"]: t for t in self.call("trigger.get", hostids=ids, filter={"status": 0})}
        for kind, title in SERVICES.items():
            expected = http if kind == "http" else 1
            def history(field, typ):
                return self.call("history.get", history=typ, itemids=[items[f"lab.{kind}.{field}"]],
                                 time_from=since, sortfield="clock", sortorder="DESC", limit=1)
            states = history("ok", 3)
            if not states or int(states[0]["value"]) != expected:
                raise RuntimeError(title, "aguardando disponibilidade", expected)
            latency = history("ms", 0)
            if expected and (not latency or latency[0]["clock"] != states[0]["clock"]):
                raise RuntimeError(title, "aguardando latência")
            if not expected and latency and int(latency[0]["clock"]) >= int(states[0]["clock"]):
                raise RuntimeError(title, "latência registrada durante falha")
            for suffix, value in [(" indisponível", 1-expected), (" sem coleta", 0)]:
                t = triggers.get(title+suffix)
                if not t or t["state"] != "0" or int(t["value"]) != value:
                    raise RuntimeError("Verifique a trigger", title+suffix)
            print(title, "disponibilidade", expected, "· triggers conferidas")

    def setup(self, reader):
        # A instalação oficial inclui um host de exemplo sem agente neste projeto.
        for row in self.call("host.get", filter={"host": "Zabbix server"}):
            if row["status"] == "0":
                self.call("host.update", hostid=row["hostid"], status=1)
        group = self.ensure("hostgroup", "name", name=GROUP)
        host = self.ensure("host", "host", host=HOST, groups=[dict(groupid=group)])
        users = self.ensure("usergroup", "name", name="InfraLab leitores",
                            hostgroup_rights=[dict(id=group, permission=2)])
        role = self.call("role.get", filter={"name": "User role"})[0]["roleid"]
        self.ensure("user", "username", username="grafana", passwd=reader,
                    roleid=role, usrgrps=[dict(usrgrpid=users)])
        self.configure(host)

    def configure(self, host):
        items = {i["key_"]: i["itemid"] for i in self.call("item.get", hostids=[host])}
        triggers = {t["description"]: t["triggerid"] for t in self.call("trigger.get", hostids=[host])}

        def item(key, **spec):
            if key not in items:
                items[key] = self.call("item.create", hostid=host, key_=key, **spec)["itemids"][0]
            else:
                changes = {k: spec[k] for k in ("preprocessing", "timeout") if k in spec}
                self.call("item.update", itemid=items[key], **changes)
            return items[key]

        for kind, title in SERVICES.items():
            parent = item(f"probe[{kind}]", type=10, value_type=4, delay="30s", timeout="8s",
                          history="1d", name=title+" JSON")
            for field, label in FIELDS.items():
                item(f"lab.{kind}.{field}", name=title+" - "+label, type=18,
                     value_type=3 if field == "ok" else 0, master_itemid=parent,
                     units="" if field == "ok" else "ms", history="7d", trends="30d",
                     preprocessing=[dict(type=12, params="$."+field, error_handler=1 if field == "ms" else 0,
                                         error_handler_params="")])
            path = f"/{HOST}/lab.{kind}.ok"
            for suffix, expression, priority in [
                (" indisponível", f"last({path})=0 and nodata({path},2m)=0", 4),
                (" sem coleta", f"nodata({path},2m)=1", 3),
            ]:
                name = title+suffix
                tid = triggers.get(name)
                if suffix == " indisponível" and not tid:
                    tid = triggers.get(title+" indisponível ou sem coleta")
                spec = dict(description=name, expression=expression, priority=priority,
                            recovery_mode=0)
                if tid:
                    self.call("trigger.update", triggerid=tid, recovery_expression="", **spec)
                else:
                    self.call("trigger.create", **spec)


def availability_style(defaults):
    # O corte intermediário evita posicionar a transição no máximo do gráfico.
    defaults.update(unit="percentunit", min=0, max=1, noValue="Sem dados",
                    color={"mode": "thresholds"},
                    thresholds={"mode": "absolute", "steps": [
                        {"color": "gray", "value": None},
                        {"color": "red", "value": 0},
                        {"color": "green", "value": 0.5}]})
    mappings = defaults.get("mappings", [])
    defaults["mappings"] = [
        {"type": "special", "options": {"match": "null",
         "result": {"text": "Sem dados", "color": "gray"}}}
    ] + [m for m in mappings if not (m["type"] == "special" and m["options"]["match"] == "null")]
    defaults.setdefault("custom", {}).update(spanNulls=False, gradientMode="scheme", fillOpacity=0,
                                                thresholdsStyle={"mode": "off"})


def dashboard():
    panels = []
    for x, title in enumerate(SERVICES.values()):
        for y, (field, label) in enumerate(FIELDS.items()):
            name = title+" - "+label
            query = dict(refId="A", datasource=DS, queryType="0", group={"filter": GROUP},
                         host={"filter": HOST}, itemTag={"filter": ""}, item={"filter": name},
                         application={"filter": ""}, functions=[], options={"showDisabledItems": False})
            defaults = {"unit": "ms", "min": 0, "custom": {
                "spanNulls": False, "insertNulls": 45000, "showPoints": "always", "pointSize": 4}}
            if field == "ok":
                availability_style(defaults)
                defaults["custom"].update(lineInterpolation="stepAfter")
            panels.append(dict(id=len(panels)+1, type="timeseries", title=name,
                               description=("0 = indisponível · 1 = disponível · lacuna = sem coleta"
                                            if field == "ok" else "Somente tentativas bem-sucedidas"), datasource=DS,
                               targets=[query], gridPos=dict(x=x*12, y=y*9, w=12, h=9),
                               fieldConfig={"defaults": defaults, "overrides": []}))
    return dict(uid="infralab", title="InfraLab · HTTP e DNS", schemaVersion=39,
                refresh="30s", time={"from": "now-1h", "to": "now"}, panels=panels)


def grafana(password, setup=False, since=0, http=1, colors=False):
    auth = base64.b64encode(("admin:"+password).encode()).decode()

    def call(path, data=None):
        return api("http://127.0.0.1:3000/api/"+path, data, {"Authorization": "Basic "+auth})

    wait_for(lambda: call("health"))
    plugin = call("plugins/alexanderzobnin-zabbix-app/settings")
    if not plugin["enabled"] or plugin["info"]["version"] != "6.13.0":
        raise RuntimeError("Verifique a versão e a ativação do plugin Zabbix")
    if colors:
        current = call("dashboards/uid/infralab")
        board = current["dashboard"]
        for title in SERVICES.values():
            name = title+" - "+FIELDS["ok"]
            matches = [p for p in board["panels"] if p.get("title") == name]
            if len(matches) != 1:
                raise RuntimeError("Painel ausente ou duplicado", name)
            availability_style(matches[0]["fieldConfig"]["defaults"])
        call("dashboards/db", dict(dashboard=board, folderUid=current["meta"].get("folderUid", ""),
                                   overwrite=False, message="Cores de disponibilidade HTTP e DNS"))
        return
    if setup:
        call("dashboards/db", dict(dashboard=dashboard(), overwrite=True))
        return
    panels = call("dashboards/uid/infralab")["dashboard"]["panels"]
    if len(panels) != 4:
        raise RuntimeError("Painéis incompletos")

    def samples():
        now = int(time.time()*1000)
        for panel in panels:
            query = dict(panel["targets"][0], intervalMs=1000, maxDataPoints=500)
            result = call("ds/query", {"queries": [query], "from": str(now-150000),
                                       "to": str(now)})["results"]["A"]
            if result.get("error"):
                raise RuntimeError(panel["title"], result["error"])
            frames = result.get("frames", [])
            points = []
            for frame in frames:
                values = frame["data"]["values"]
                if len(values) >= 2:
                    points.extend((ts, v) for ts, v in zip(*values[:2]) if v is not None)
            expected = http if panel["gridPos"]["x"] == 0 else 1
            if panel["gridPos"]["y"] != 0 and not expected:
                continue  # A ausência de latência é conferida no histórico do Zabbix.
            if not points or max(points)[0] < max(since*1000, now-90000):
                raise RuntimeError("Sem amostra recente", panel["title"], result.get("error"))
            value = max(points)[1]
            print(panel["title"], value, flush=True)
            if panel["gridPos"]["y"] == 0 and value != expected:
                raise RuntimeError("Estado diferente do esperado", panel["title"])
    wait_for(samples, 150)

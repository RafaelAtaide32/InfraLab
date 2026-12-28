import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

DIR = Path(".bridge")
CONFIG = DIR/"config.json"
COMPOSE = ["docker","compose","-f","bridge.yaml"]
SERVICES = {
    "infralab-fase01": {"nginx":"Nginx","coredns":"CoreDNS"},
    "infralab-fase03": {"postgres":"PostgreSQL","web":"Zabbix Web","server":"Zabbix Server","grafana":"Grafana"},
    "infralab-fase04": {"db":"MariaDB","glpi":"GLPI"},
}


def provision(full, payload):
    script = Path("provision.php").read_text().removeprefix("<?php")
    res = subprocess.run([*full,"exec","-T","-u","www-data","-w","/var/www/glpi",
                          "glpi","php","-r",script], input=json.dumps(payload),
                         text=True, capture_output=True)
    match = re.search(r"^RESULT (.+)$", res.stdout, re.M)
    if res.returncode or not match:
        detail = re.search(r"^FAIL ([a-zA-Z0-9_\\. :\-]+)$",res.stdout,re.M)
        sys.exit("Falha no provisionamento GLPI. "+(detail[1] if detail else f"PHP {res.returncode}"))
    return json.loads(match[1])


def inventory(full, output):
    assets = {"Docker Engine":output("docker","version","--format","{{.Server.Version}}")}
    for project, services in SERVICES.items():
        for service, title in services.items():
            ids = output("docker","ps","-q","--filter","label=com.docker.compose.project="+project,
                         "--filter","label=com.docker.compose.service="+service).split()
            if len(ids)!=1:
                sys.exit("Verifique o serviço ativo "+title)
            assets[title] = output("docker","inspect","--format","{{.Config.Image}}",ids[0])
    system = output("docker","info","--format","{{.OperatingSystem}} · {{.Architecture}} · {{.NCPU}} CPUs · {{.MemTotal}} bytes")
    result = provision(full,dict(assets=assets,system=system))
    if set(result) != set(assets)|{"Computer"}:
        sys.exit("Inventário incompleto")
    print("GLPI · computador",result["Computer"],"· instalações verificadas",len(assets))


METHODS = ["host.get", "event.get", "user.logout"]


def reconcile(z, role):
    def allowed():
        obj, = z.call("role.get", roleids=[role], output=["type"],
                      selectRules=["api.access", "api.mode", "api"])
        rules = obj["rules"]
        if any(str(n) != "1" for n in (obj["type"], rules["api.access"], rules["api.mode"])):
            sys.exit("Tipo ou política do perfil Zabbix divergente")
        return set(rules["api"])

    methods = allowed()
    if methods == set(METHODS):
        return
    if methods != {"host.get", "event.get"}:
        sys.exit("Lista de métodos divergente. Perfil preservado.")
    z.call("role.update", roleid=role, rules={"api": METHODS})
    if allowed() != set(METHODS):
        sys.exit("Não foi possível confirmar as permissões do integrador")
    print("Perfil Zabbix atualizado com user.logout")


def reader(config, repair=False):
    sys.path.insert(0,str(Path("../03-monitoramento").resolve()))
    from monitor import Zabbix
    env = Path("../03-monitoramento/.env")
    if env.is_symlink() or env.stat().st_mode & 0o077:
        sys.exit("Verifique o arquivo da Fase 03")
    password, = [l.partition("=")[2] for l in env.read_text().splitlines() if l.startswith("ZBX_PASSWORD=")]
    z=Zabbix()
    try:
        z.login(password)
        try:
            group, = z.call("usergroup.get", filter={"name":"InfraLab leitores"})
            name = "InfraLab GLPI "+config["owner"]
            if repair:
                existing, = z.call("role.get", filter={"name": name}, output=["roleid"])
                role = existing["roleid"]
            else:
                role = z.ensure("role","name",name=name,type=1,
                                rules={"api.access":1,"api.mode":1,"api":METHODS})
            users = z.call("user.get",filter={"username":"infralab-glpi"},selectUsrgrps=["usrgrpid"])
            if not users:
                if repair:
                    sys.exit("Conta do integrador ausente. Nenhuma credencial alterada.")
                z.call("user.create",username="infralab-glpi",passwd=config["zabbix"],roleid=role,
                       usrgrps=[{"usrgrpid":group["usrgrpid"]}])
            elif (users[0]["roleid"]!=role or
                  [g["usrgrpid"] for g in users[0]["usrgrps"]]!=[group["usrgrpid"]]):
                sys.exit("Conta Zabbix pré-existente com permissões divergentes")
            members = z.call("user.get", filter={"roleid":role}, output=["username"])
            if [u["username"] for u in members] != ["infralab-glpi"]:
                sys.exit("Perfil não exclusivo do integrador. Permissões preservadas.")
            reconcile(z,role)
        finally:
            z.call("user.logout")
    except RuntimeError as exc:
        sys.exit("Verifique a API Zabbix · operação "+str(exc.args[0]).split()[0])


def save(config):
    tmp=DIR/"config.tmp"
    with tmp.open("w") as file:
        json.dump(config,file)
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(CONFIG)


def bridge(action, full, output, run):
    os.environ.update(LAB_UID=str(os.getuid()),LAB_GID=str(os.getgid()))
    os.umask(0o077)
    if action=="bridge-stop":
        run(*COMPOSE,"down")
        return
    if action=="bridge-repair":
        if not CONFIG.is_file() or not (DIR/"events.sqlite").is_file():
            sys.exit("Estado do integrador ausente. Recriação cancelada.")
        run(*COMPOSE,"config","--quiet")
        reader(json.loads(CONFIG.read_text()), repair=True)
        try:
            run(*COMPOSE,"up","-d","--no-deps","--force-recreate","--wait","--wait-timeout","160","sync")
        finally:
            logs = output(*COMPOSE,"logs","--tail","12","sync")
            print(logs)
        if "Aviso de encerramento" in logs or "Sincronização concluída" not in logs:
            sys.exit("Verifique o encerramento das sessões antes de confirmar o incidente.")
    if action=="integrate":
        inventory(full,output)
        DIR.mkdir(mode=0o700,exist_ok=True)
        if DIR.is_symlink() or DIR.stat().st_mode & 0o077:
            sys.exit("Verifique permissões de .bridge")
        if not CONFIG.exists():
            if (DIR/"events.sqlite").exists():
                sys.exit("Restaure .bridge/config.json")
            save(dict(owner=secrets.token_hex(6),user=secrets.token_hex(20),app=secrets.token_hex(20),
                      zabbix="Aa9!"+secrets.token_hex(24),since=int(time.time())))
        config=json.loads(CONFIG.read_text())
        reader(config)
        result=provision(full,{k:config[k] for k in ("owner","user","app")})
        config["uid"]=int(result["uid"])
        save(config)
        run(*COMPOSE,"up","-d","--wait","--wait-timeout","160")
    run(*COMPOSE,"ps")
    if not output(*COMPOSE,"ps","-q","sync") or not (DIR/"ok").exists() or time.time()-(DIR/"ok").stat().st_mtime>150:
        sys.exit("Sincronização pendente. Consulte docker logs --tail 10 infralab-chamados-sync-1")
    with sqlite3.connect("file:.bridge/events.sqlite?mode=ro",uri=True) as db:
        print("Vínculos (evento, chamado, recuperação)", db.execute(
            "SELECT event,ticket,recovery FROM tickets ORDER BY event DESC LIMIT 10").fetchall())
    print("Última consulta às APIs concluída",time.ctime((DIR/"ok").stat().st_mtime))

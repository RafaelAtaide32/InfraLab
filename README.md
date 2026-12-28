# InfraLab

English · [Português (Brasil)](README.pt-BR.md)

I built this Linux lab to follow a service outage from the first monitoring event to the support ticket, then check what survives a restore.

In one test, **Nginx stopped responding while DNS stayed available**. Zabbix recorded the HTTP failure. A Python bridge opened a GLPI ticket and later added the recovery to that same ticket. I restored the ticket and its links to both Zabbix events in an isolated environment.

![Grafana on 27 December 2026. HTTP drops to zero and recovers while DNS stays available.](docs/evidence/grafana-incident.png)

## From alert to ticket

| Milestone | Evidence |
|---|---|
| HTTP failure | Zabbix event **15**. The DNS probe still returned the expected address. |
| 7 seconds later | GLPI created **ticket 1** through the bridge. |
| 6 min 58 s after the first event | Zabbix recorded **recovery 16**. The bridge added a follow-up and stored the link `(15, 1, 16)` in SQLite. |

The bridge waits 60 seconds between polls. The seven seconds measure one event-to-ticket interval. Detection time depends on the probes.

On 27 December 2026, Zabbix recorded the failure at **18:04:12 BRT**. GLPI displays UTC, three hours ahead. Ticket 1 opened at **21:04:19 UTC**. After the recovery at **21:11:10 UTC**, I marked the ticket **Solved** at **21:29:42 UTC**. The screenshot confirms **Solved**. A later change to **Closed** remains unverified.

![GLPI ticket 1 with the automatic recovery note and manual solution](docs/evidence/glpi-ticket.png)

<details>
<summary>Zabbix · High severity, resolved in 6 min 58 s</summary>

![HTTP trigger and resolved event on 27 December](docs/evidence/zabbix-event.png)

</details>

<details>
<summary>How the bridge correlates events and tickets</summary>

```mermaid
sequenceDiagram
    participant Z as Zabbix
    participant B as Bridge
    participant S as SQLite
    participant G as GLPI
    B->>Z: Poll for problems
    Z-->>B: Event 15
    B->>S: Check for an existing ticket
    B->>G: Create ticket
    G-->>B: Ticket 1
    B->>S: Link event 15 to ticket 1
    B->>Z: Check for recovery
    Z-->>B: Recovery 16
    B->>G: Add follow-up to ticket 1
    B->>S: Record recovery 16
```

</details>

[Incident 004](docs/incidents/004.md) and [test 005](docs/incidents/005.md) cover the same cycle. [Incident 003](docs/incidents/003.md) explains an earlier monitoring issue. A failed HTTP check could appear as missing data. The revised probes record a failed check as **0** and use a separate alert for missing samples.

## How the services connect

Nine containers run across four Docker Compose projects. Arrows show which component initiates each interaction. SQLite is a file kept by the bridge.

```mermaid
flowchart TD
    G["Grafana"] -->|API| W["Zabbix Web"]
    B["Python bridge"] -->|JSON-RPC| W
    B -->|REST| L["GLPI"]
    B --> S["SQLite"]
    L --> M["MariaDB"]
    W --> P["PostgreSQL"]
    W --> Z["Zabbix Server"]
    Z --> P
    Z -->|HTTP| N["Nginx"]
    Z -->|DNS| D["CoreDNS"]
```

Every 30 seconds, Zabbix checks HTTP at the fixed Nginx address with the service hostname in the request. A separate probe asks CoreDNS whether `web.infralab.test` resolves to `172.29.240.10`. This makes it possible to investigate the web service and name resolution independently.

The host publishes Nginx on port `8080`, Zabbix Web on `8081`, GLPI on `8082` and Grafana on `3000`, all on `127.0.0.1`. Remote administration uses SSH port forwarding. The databases stay on separate internal networks. Internal HTTP traffic is unencrypted.

<details>
<summary>Grafana · Normal operation</summary>

![Availability and latency of HTTP and DNS over one hour](docs/evidence/grafana-dashboard.png)

</details>

<details>
<summary>GLPI · Software inventory</summary>

The lab script registered Docker Engine and eight software installations on one host. GLPI lists all nine entries with automatic inventory disabled.

![Nine software records on one Docker host](docs/evidence/glpi-inventory.png)

</details>

<details>
<summary>Bash · Nine running containers and four HTTP responses</summary>

![Nine running containers, three HTTP 200 responses and one Grafana redirect](docs/evidence/infrastructure-health.png)

</details>

## What the restore proved

I paused services that write data while keeping both database engines online. The format 2 backup took **13.10 s**, including a **10.01 s** maintenance window. The archive contained 39,575,585 bytes and matched its SHA-256 manifest.

Two isolated restores of the same archive took **24.11 s** and **64.37 s**, including cleanup. Both runs checked MariaDB accounts and grants, read ticket 1 using the GLPI database account, verified SQLite integrity and the event link, and checked for Grafana and GLPI files. No temporary containers, volumes or networks remained after either run.

![Second restore with ticket 1, SQLite link and cleanup confirmed in 64.37 seconds](docs/evidence/backup-restore.png)

This tested data recovery. Rebuilding all services on another host remains unverified. [Restore procedure](fases/05-backup-recuperacao/) · [PostgreSQL role conflict](docs/incidents/006.md)

> Backups contain credentials and are unencrypted. Keep archives, manifests and local state private.

## Trying the lab

> **Use a separate Docker daemon if another copy exists.** Fixed project, network and volume names can affect an existing deployment even when the directories differ. All measurements above come from the original lab. A clean deployment of this public copy remains unverified.

Use Linux with Docker Engine access, Compose supporting `--wait` and `gw_priority`, Bash, Python 3.12+, iproute2, curl and standard GNU tools. Allow internet access for images and the Grafana plugin. Check the four host ports and `172.29.240.0/24` for conflicts. Let the scripts generate local credentials.

The following proposed sequence starts at the repository root. Phase 02 includes Nginx. Run it directly to keep Nginx and CoreDNS in the same project.

```bash
(
  set -e
  cd fases/02-rede-dns
  ./lab up
  ./lab test
  cd ../03-monitoramento
  ./lab up
  ./lab test
  cd ../04-glpi
  ./lab up
  ./lab integrate
  ./lab bridge-test
  cd ../06-automacao
  ./lab health
)
```

Check the HTTP responses in the output. The health command can return success despite HTTP failures. Phase 03 `finish` depends on historical records. Phase 05 restore checks expect ticket 1 and link `(15, 1, 16)`, which a new deployment will lack. PowerShell and the revised GLPI shutdown timeout still need operational testing.

## Explore the repository

The detailed guides and [test record](PROGRESS.md) are in Portuguese.

[01 · Web service](fases/01-linux-docker/) · [02 · DNS](fases/02-rede-dns/) · [03 · Monitoring](fases/03-monitoramento/) · [04 · Tickets and assets](fases/04-glpi/) · [05 · Recovery](fases/05-backup-recuperacao/) · [06 · Automation](fases/06-automacao/)

I used Codex to help write scripts and documentation. I ran the operational tests on the original Linux host and reviewed the results.

# InfraLab

[English](README.md) · Português (Brasil)

Montei este laboratório Linux para acompanhar uma falha de serviço desde o primeiro evento de monitoramento até o chamado de suporte e verificar quais dados eu conseguiria recuperar de um backup.

Em um dos testes, **o Nginx parou de responder e o DNS continuou funcionando**. O Zabbix registrou a falha HTTP. Um integrador em Python abriu um chamado no GLPI e registrou a recuperação no mesmo chamado. Depois, restaurei o chamado e o vínculo com os eventos em um ambiente isolado.

![Grafana em 27/12/2026. O HTTP cai a zero e se recupera enquanto o DNS continua disponível.](docs/evidence/grafana-incident.png)

## Do alerta ao chamado

| Momento | Evidência |
|---|---|
| Falha HTTP | O Zabbix registrou o **evento 15**. A consulta DNS continuou retornando o endereço esperado. |
| 7 segundos depois | O integrador abriu o **chamado 1** no GLPI. |
| 6 min e 58 s após o primeiro evento | O Zabbix registrou a **recuperação 16**. O integrador adicionou um acompanhamento e gravou o vínculo `(15, 1, 16)` no SQLite. |

O integrador aguarda 60 segundos entre consultas. Os sete segundos medem o intervalo entre o evento e a abertura do chamado nessa ocorrência. O tempo de detecção depende das sondas.

Em 27/12/2026, o Zabbix registrou a falha às **18:04:12 de Brasília**. O GLPI usa UTC, três horas à frente. O chamado 1 foi aberto às **21:04:19 UTC**. Após a recuperação às **21:11:10 UTC**, registrei a solução manual às **21:29:42 UTC**. A captura mostra o status **Solved**, sem confirmação de mudança posterior para **Closed**.

![Chamado 1 no GLPI com acompanhamento automático e solução manual](docs/evidence/glpi-ticket.png)

<details>
<summary>Zabbix · Severidade High e recuperação em 6 min e 58 s</summary>

![Trigger HTTP e evento recuperado em 27 de dezembro](docs/evidence/zabbix-event.png)

</details>

<details>
<summary>Como o integrador relaciona eventos e chamados</summary>

```mermaid
sequenceDiagram
    participant Z as Zabbix
    participant B as Integrador
    participant S as SQLite
    participant G as GLPI
    B->>Z: Consultar problemas
    Z-->>B: Evento 15
    B->>S: Verificar vínculo existente
    B->>G: Abrir chamado
    G-->>B: Chamado 1
    B->>S: Vincular evento 15 ao chamado 1
    B->>Z: Consultar recuperação
    Z-->>B: Recuperação 16
    B->>G: Adicionar acompanhamento ao chamado 1
    B->>S: Registrar recuperação 16
```

</details>

O [incidente 004](docs/incidents/004.md) e o [teste 005](docs/incidents/005.md) documentam o mesmo ciclo. O [incidente 003](docs/incidents/003.md) explica um problema anterior do monitoramento. Uma falha HTTP podia aparecer como ausência de dados. Após a correção, a sonda registra **0** quando o teste falha e um alerta separado indica a falta de amostras.

## Como os serviços se conectam

Nove containers compõem quatro projetos Docker Compose. As setas indicam quem inicia cada comunicação. O integrador mantém o SQLite em arquivo.

```mermaid
flowchart TD
    G["Grafana"] -->|API| W["Zabbix Web"]
    B["Integrador Python"] -->|JSON-RPC| W
    B -->|REST| L["GLPI"]
    B --> S["SQLite"]
    L --> M["MariaDB"]
    W --> P["PostgreSQL"]
    W --> Z["Zabbix Server"]
    Z --> P
    Z -->|HTTP| N["Nginx"]
    Z -->|DNS| D["CoreDNS"]
```

A cada 30 segundos, o Zabbix testa o HTTP pelo IP fixo do Nginx e mantém o nome do serviço na requisição. Outra sonda consulta o CoreDNS para verificar se `web.infralab.test` resolve para `172.29.240.10`. Assim, é possível investigar o serviço web e a resolução de nomes separadamente.

O host publica Nginx na porta `8080`, Zabbix Web na `8081`, GLPI na `8082` e Grafana na `3000`, todas em `127.0.0.1`. A administração remota usa encaminhamento de portas por SSH. Os bancos ficam em redes internas separadas. O tráfego HTTP interno circula sem criptografia.

<details>
<summary>Grafana · Operação normal</summary>

![Disponibilidade e latência de HTTP e DNS durante uma hora](docs/evidence/grafana-dashboard.png)

</details>

<details>
<summary>GLPI · Inventário de software</summary>

O script do laboratório cadastrou o Docker Engine e mais oito instalações de software em um computador. O GLPI lista os nove registros com o inventário automático desativado.

![Nove registros de software no host Docker](docs/evidence/glpi-inventory.png)

</details>

<details>
<summary>Bash · Nove containers em execução e quatro respostas HTTP</summary>

![Nove containers em execução, três respostas HTTP 200 e um redirecionamento do Grafana](docs/evidence/infrastructure-health.png)

</details>

## O que a restauração comprovou

Pausei os serviços que gravam dados e mantive os dois bancos em execução. O backup no formato 2 levou **13,10 s**, incluindo uma janela de manutenção de **10,01 s**. O arquivo tinha 39.575.585 bytes e o SHA-256 conferiu com o manifesto.

Duas restaurações isoladas do mesmo arquivo levaram **24,11 s** e **64,37 s**, incluindo a limpeza. O teste conferiu contas e privilégios do MariaDB, consultou o chamado 1 com a conta de banco do GLPI, verificou a integridade do SQLite e o vínculo entre eventos e confirmou a presença dos arquivos do Grafana e do GLPI. Nenhum container, volume ou rede temporária das duas execuções permaneceu no host.

![Segundo teste em 64,37 segundos com chamado 1, vínculo SQLite e limpeza confirmados](docs/evidence/backup-restore.png)

O teste demonstrou a recuperação dos dados. A reconstrução de todos os serviços em outro host continua pendente de validação. [Procedimento](fases/05-backup-recuperacao/) · [Conflito de role no PostgreSQL](docs/incidents/006.md)

> Os backups contêm credenciais e ficam sem criptografia. Mantenha os pacotes, manifestos e arquivos de estado fora do repositório público.

## Como testar

> **Use um daemon Docker separado se já houver outra cópia.** Os nomes fixos de projetos, redes e volumes podem afetar uma instalação existente mesmo em diretórios diferentes. As medições acima vêm do laboratório original. A implantação desta cópia pública em ambiente limpo ainda precisa ser validada.

Use Linux com acesso ao Docker Engine, Compose com suporte a `--wait` e `gw_priority`, Bash, Python 3.12+, iproute2, curl e ferramentas GNU usuais. A instalação inicial usa internet para baixar imagens e o plugin do Grafana. Confira se as quatro portas e a sub-rede `172.29.240.0/24` estão livres. Deixe os scripts gerarem as credenciais locais.

A sequência proposta parte da raiz do repositório. Comece pela Fase 02, que já inclui o Nginx e mantém os dois serviços no mesmo projeto Compose.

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

Confira as respostas HTTP na saída. O comando de saúde pode retornar sucesso mesmo com falhas HTTP. O `finish` da Fase 03 depende de registros históricos. Os testes de restauração da Fase 05 exigem o chamado 1 e o vínculo `(15, 1, 16)`, ausentes em uma instalação nova. O PowerShell e o novo prazo para encerrar o GLPI ainda precisam de validação operacional.

## Guias e registros

[01 · Serviço web](fases/01-linux-docker/) · [02 · DNS](fases/02-rede-dns/) · [03 · Monitoramento](fases/03-monitoramento/) · [04 · Chamados e ativos](fases/04-glpi/) · [05 · Recuperação](fases/05-backup-recuperacao/) · [06 · Automação](fases/06-automacao/)

Usei o Codex como apoio na escrita dos scripts e da documentação. Executei os testes operacionais no host Linux original e revisei os [resultados](PROGRESS.md).

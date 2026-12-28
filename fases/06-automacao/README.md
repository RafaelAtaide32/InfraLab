# Fase 06 · Bash e PowerShell

Os comandos operam os projetos Compose existentes. Não instalam serviços, não alteram políticas de reinício e não publicam portas. O Bash usa Docker, Compose, curl e ferramentas padrão do host. O PowerShell usa Docker Desktop ou Docker Engine acessível pelo CLI. Os logs locais ficam em `logs/`, modo 700 para o diretório e 600 para o arquivo, com valores de credenciais removidos das linhas de diagnóstico.

## Operação

No Linux:

```sh
cd fases/06-automacao
./lab up
./lab health
./lab report
./lab diagnose
./lab down
```

PowerShell · execução nativa no Windows pendente de validação. Os comandos dependem dos utilitários Linux das fases anteriores.

```powershell
Set-Location fases/06-automacao
./lab.ps1 up
./lab.ps1 health
./lab.ps1 report
./lab.ps1 diagnose
./lab.ps1 down
```

O comando `up` chama a verificação de rede da Fase 02 e inicializa Nginx/CoreDNS pelos arquivos integrados sob o projeto Compose `infralab-fase01`. Não chama depois o Compose base isolado da Fase 01. Aguarda os serviços PostgreSQL, Zabbix Web/Server e Grafana, inicia GLPI/MariaDB e, por último, integra o sincronizador de chamados. Os comandos existentes mantêm suas próprias verificações e credenciais locais. Os testes de regressão estão em `tests/test_sequence.py`.

O comando `down` para o integrador, GLPI/MariaDB, monitoramento e os serviços de rede e HTTP. O comando interno `bridge-stop` remove o container do integrador. Os vínculos permanecem em `.bridge/`. Os demais serviços são parados com `stop`. O GLPI recebe até 60 segundos para encerramento gracioso antes de o Docker enviar SIGKILL. No Bash, falhas de parada são retornadas ao operador depois das tentativas nas demais composições.

## Verificação e diagnóstico

`health` lista os estados Docker das quatro composições e consulta as portas locais HTTP. `report` acrescenta consumo atual dos containers, armazenamento do daemon e host, e os pacotes de backup com tamanho e verificação SHA-256. `diagnose` coleta os últimos 30 registros dos nove containers esperados e remove padrões comuns de credenciais antes de gravar e exibir os resultados. Os logs não incluem saída expandida do Compose nem arquivos `.env`.

A ordem do início aguarda a prontidão declarada nos serviços. Containers sem healthcheck são considerados prontos quando estão em execução. Se uma etapa falhar, o script retorna erro e preserva a saída filtrada no log diário para investigação.

O retorno zero de `health` não garante disponibilidade HTTP. Confira os códigos exibidos. O relatório de consumo inclui outros containers do daemon. Antes do primeiro backup, `report` retorna erro na verificação dos pacotes. Trate os logs como privados mesmo após filtragem.

## Estado da fase

Implementação Bash e PowerShell concluída. Sintaxe Bash e verificações estáticas locais aprovadas. Em 28/12/2026, a inicialização idempotente e a parada e reinicialização dos nove containers foram confirmadas no host. Interfaces HTTP e integração estavam operacionais; consumo pontual agregado de 724,91 MiB de RAM e 1,31% de CPU. Dois pacotes de backup passaram na validação SHA-256 e os vínculos SQLite permaneceram preservados após a reinicialização. A validação operacional PowerShell permanece pendente.

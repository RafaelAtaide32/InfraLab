# InfraLab · Evidências e limitações da v1.0

As medições correspondem ao laboratório original em Linux. A instalação desta distribuição em host limpo permanece pendente. Use um daemon Docker independente para evitar conflitos com projetos, redes e volumes homônimos. Os arquivos `.env.example` descrevem os campos das fases 03 e 04. Deixe os comandos `./lab up` dessas fases gerarem os arquivos locais. O integrador gera seu próprio estado privado.

## Serviços e monitoramento

HTTP 200 confirmado pelo host e pela rede interna. O CoreDNS resolveu `web.infralab.test` para `172.29.240.10`. A consulta à API confirmou o ciclo de indisponibilidade e recuperação do [incidente 003](docs/incidents/003.md).

### Encerramento da Fase 03

Rotação da Fase 03 validada no host em 22/12/2026. PostgreSQL, Zabbix e painéis com novas amostras conferidos. O encerramento pertence ao laboratório original.

## Integração e recuperação

O [incidente 004](docs/incidents/004.md) registrou 7 s entre alerta e chamado. Os vínculos SQLite conferidos foram `(15, 1, 16)` e `(17, 2, 18)`. A coincidência do segundo ciclo com manutenção planejada não foi confirmada. A recuperação adiciona acompanhamento ao chamado. Em 27/12/2026 às 21:29:42 UTC, a solução manual deixou o [chamado 1](docs/evidence/glpi-ticket.png) em **Solved**. Não há confirmação de **Closed**.

O [inventário do GLPI](docs/evidence/glpi-inventory.png) mostra nove instalações cadastradas pelo script em um computador, com inventário automático desativado. O levantamento inclui Docker Engine e as imagens de oito serviços.

Dois backups tiveram o SHA-256 conferido. O mesmo pacote de formato 2 foi restaurado em 24,11 s e [64,37 s](docs/evidence/backup-restore.png), incluindo a limpeza. Não restaram containers, volumes ou redes temporários em nenhuma das duas execuções. A [restauração isolada](fases/05-backup-recuperacao/README.md) depende de registros históricos. A reconstrução integral em outro host não foi validada.

## Automação

Inicialização idempotente, parada e retomada dos nove serviços confirmadas em Bash. Interfaces HTTP e integração operacionais após a retomada. Consumo agregado pontual de 724,91 MiB de RAM e 1,31% de CPU. PowerShell pendente de validação.

O GLPI apresentou saída 137 durante uma parada. O prazo de 60 s do Compose ainda requer validação. A captura de backup usa parada própria de 30 s. Permanecem em investigação os erros de assinatura de tokens do Grafana e os avisos de autenticação depreciada do Zabbix.

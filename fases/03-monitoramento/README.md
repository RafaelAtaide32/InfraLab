# Fase 03 · Monitoramento

## Operação

Na raiz do InfraLab, com a Fase 02 ativa, Python 3 e Docker Compose disponíveis, execute os comandos abaixo. A primeira execução depende de acesso aos registros de imagens e ao catálogo de plugins do Grafana.

```sh
cd fases/03-monitoramento
./lab up
./lab test
```

O comando `up` verifica a rede interna e os IPs da Fase 02, testa a disponibilidade das portas para serviços parados, valida o Compose e inicializa os quatro serviços. Em seguida, configura o Zabbix pela API e grava o dashboard no Grafana. Repetir o comando preserva os itens e triggers já criados e sobrescreve o dashboard InfraLab.

O comando `test` confere as dependências da sonda no container, consulta os quatro painéis pela API do Grafana e aguarda novas amostras no Zabbix e no Grafana. Exige disponibilidade igual a 1 nos dois serviços, tempos de resposta recentes e triggers ativas em estado OK com recuperação configurada. Ao final, exibe o consumo dos containers. A validação não provoca interrupções.

- `./lab ps` consulta o estado dos containers.
- `./lab stop` para somente o monitoramento. Use `./lab up` para retomar.
- `./lab down` remove containers e redes da Fase 03 e preserva volumes, credenciais e a rede externa. Execute antes de remover a rede da Fase 02.
- Em caso de falha, consulte `docker compose logs --tail 40 server web grafana postgres` neste diretório. Revise os logs antes de compartilhar.

## Acesso e persistência

| Interface local | Conta | Campo em `.env` |
|---|---|---|
| [Zabbix Web](http://127.0.0.1:8081) | Admin | ZBX_PASSWORD |
| [Grafana · InfraLab](http://127.0.0.1:3000/d/infralab) | admin | GF_PASSWORD |

O primeiro `up` gera segredos aleatórios em `.env` com modo 600, excluído do Git. A automação troca a senha inicial do Admin do Zabbix e cria uma conta de leitura para o Grafana. Se a inicialização parar antes dessa troca, interrompa a fase com `./lab stop` até corrigir a falha. Quem tem acesso ao daemon pode inspecionar as variáveis dos serviços. Evite compartilhar a saída expandida do Compose.

Preserve o arquivo junto dos backups dos volumes `infralab-fase03_pg` e `infralab-fase03_grafana`. O primeiro contém o banco do Zabbix e o segundo, os dados locais e plugins do Grafana. Alterar o arquivo isoladamente não troca as senhas persistidas.

## Arquitetura e versões

- [Zabbix Server e Web 7.0.32 LTS](https://www.zabbix.com/rn/rn7.0.32) em Alpine. Apenas o Server participa de `infralab-interna`. Executa [sondas externas](probe) sem agente no host.
- [PostgreSQL 16.16](https://www.postgresql.org/docs/release/16.16/) na rede interna `dados`, acessível ao Server e ao Web. O usuário da aplicação é proprietário apenas do banco zabbix, sem privilégios de superusuário.
- [Grafana 13.4.1](https://github.com/grafana/grafana/releases/tag/v13.4.1) e Web compartilham a rede `painel`. O [plugin Grafana-Zabbix 6.13.0](https://github.com/grafana/grafana-zabbix/blob/v6.13.0/src/plugin.json) exige Grafana 11.6 ou superior. A [fonte provisionada](datasource.yaml) usa a [API do Zabbix 7](https://grafana.com/docs/plugins/alexanderzobnin-zabbix-app/latest/configure/) com acesso de leitura ao grupo InfraLab.
- O Compose mantém usuários e capabilities padrão das imagens, sem privilégios adicionais, com `no-new-privileges`. Nenhuma sonda usa ICMP. Os scripts são montados somente para leitura. A inicialização do PostgreSQL mantém o mecanismo nativo de ajuste de permissões do volume.

## Coleta

A cada 30 segundos, o Server mede o tempo das tentativas bem-sucedidas em milissegundos e registra disponibilidade binária. A consulta DNS exige que `172.29.240.2:53` responda com o registro A `172.29.240.10` para `web.infralab.test`. A sonda HTTP usa esse endereço fixo com o nome original na requisição e exige HTTP 200. Assim é possível distinguir falhas do DNS e do HTTP.

A trigger High indica indisponibilidade quando há um zero recente. Após dois minutos sem amostras, a trigger de ausência de coleta assume o alerta, com severidade Average. Uma nova amostra encerra a ausência e determina o estado do serviço. O painel de disponibilidade usa degraus, vermelho para zero e verde para um. Intervalos acima de 45 segundos interrompem a linha. A latência só é registrada em caso de sucesso. Retenção de um dia para JSON, sete dias para itens numéricos e 30 dias para tendências.

## Validação do incidente 003

Neste diretório, use `./lab apply` para atualizar os itens, triggers e dashboard existentes sem exigir o Nginx ativo. O provisionamento de `./lab up` mantém as mesmas definições. Com o Nginx ainda parado, use `./lab test-down` para exigir uma nova amostra HTTP 0 sem latência correspondente, DNS 1, alertas coerentes e confirmação do zero no Grafana. O comando não interrompe serviços. Após a recuperação, use `./lab test` para confirmar HTTP e DNS em 1 com latências e triggers em OK.

## Encerramento e manutenção

A rotação coordenada foi validada no laboratório original. O comando `./lab finish` depende do registro de encerramento em `PROGRESS.md` e já consta como concluído. A consulta `./lab recovery` busca o horário e o nome da trigger do [incidente 003](../../docs/incidents/003.md). Ambos são procedimentos históricos e ficam fora da instalação inicial.

A rotação independente com `./lab rotate` altera credenciais do PostgreSQL, Zabbix e Grafana e a chave da instância Grafana. A rotina pressupõe uma única fonte Zabbix reprovisionada. Preserve os volumes e a configuração em backup privado. Há interrupção temporária do monitoramento. Em caso de falha, preserve `.rotate` e `.env` e confira a etapa registrada antes de retomar a rotação. Evite operações simultâneas.

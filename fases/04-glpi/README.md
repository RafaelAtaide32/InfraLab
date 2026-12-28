# Fase 04 · GLPI

O [GLPI 11.0.14](https://github.com/glpi-project/glpi/releases/tag/11.0.14) usa a [imagem oficial](https://github.com/glpi-project/docker-images) e [MariaDB 11.4.14 LTS](https://mariadb.com/docs/release-notes/community-server/11.4/11.4.14). A versão supera o mínimo 10.6 da [matriz de compatibilidade](https://glpi-install.readthedocs.io/en/latest/prerequisites.html).

Após a Fase 03, com a rede da Fase 02 ativa, execute `./lab up` neste diretório. A instalação inicial usa apenas a rede interna de dados. A rotina verifica a página de login, configura a senha de glpi e desativa as contas tech, normal e post-only. Só então conecta a aplicação à rede infralab-interna com o alias Docker glpi e publica [GLPI local](http://127.0.0.1:8082). A integração é de rede. O CoreDNS permanece inalterado.

- A conta administrativa é `glpi`. A senha está no campo `GLPI_ADMIN_PASSWORD` do arquivo local `.env`, gerado com modo 600 e excluído do Git.
- `./lab ps` consulta os containers. `./lab test` verifica página HTTP, hash da senha inicial, contas de exemplo, redes e portas, e exibe consumo. Se mudar a senha administrativa pela interface, sincronize esse campo para manter o teste válido.
- `./lab stop` interrompe a fase. `./lab up` retoma e valida. `./lab down` remove containers e redes locais, mantendo a rede compartilhada e os volumes.
- Preserve em conjunto o banco `infralab-fase04_db`, o volume `infralab-fase04_glpi` e o arquivo de configuração protegido. Remova a pilha antes de desmontar a rede da Fase 02. O MariaDB não possui portas publicadas.

## Administração local

Acesse [GLPI](http://127.0.0.1:8082) com o usuário `glpi`. Em um editor local privado, consulte somente o campo `GLPI_ADMIN_PASSWORD` em `fases/04-glpi/.env`. Não copie o arquivo para o chat nem registre a tela. Em Wayland com wl-clipboard disponível, a alternativa abaixo copia apenas a senha para uma colagem, sem imprimi-la no terminal. Evite esta opção se o gerenciador de área de transferência guardar histórico.

```sh
sed -n 's/^GLPI_ADMIN_PASSWORD=//p' .env | wl-copy --trim-newline --paste-once
```

## Inventário e chamados

Com os serviços das fases anteriores ativos, execute `./lab integrate`. Esse comando inclui `./lab test`, importa o inventário, cria as contas técnicas e inicia apenas o integrador. Use `./lab inventory` para uma nova importação isolada. Confira em **Ativos → Computadores** o registro InfraLab - host Docker e as instalações associadas. O inventário usa os dados do daemon local e as imagens dos oito containers ativos. Registra Docker Engine, Nginx, CoreDNS, PostgreSQL, Zabbix Server, Zabbix Web, Grafana, MariaDB e GLPI. Preserva versões anteriores e não remove itens manuais. A [listagem do laboratório](../../docs/evidence/glpi-inventory.png) confirma nove instalações cadastradas pelo script em um computador, com inventário automático desativado. O provisionamento local usa os modelos PHP do GLPI 11 e precisa ser revisto antes de atualizar a versão.

O [webhook oficial do Zabbix](https://www.zabbix.com/integrations/glpi) é uma opção de envio direto. Neste laboratório um serviço Compose separado consulta [event.get](https://www.zabbix.com/documentation/7.0/en/manual/api/reference/event/get) a cada minuto e utiliza a [API REST V1 do GLPI](https://github.com/glpi-project/glpi/blob/11.0.14/src/Glpi/Api/APIRest.php). O acesso por token é habilitado no GLPI com cliente limitado à sub-rede do laboratório. A conta Zabbix pertence ao grupo de leitura InfraLab leitores com lista de métodos host.get, event.get e user.logout. O perfil GLPI é restrito à criação e leitura de chamados próprios e acompanhamentos públicos. O serviço não recebe as credenciais administrativas, não monta o socket Docker e não publica portas.

A primeira execução define o início da coleta. Não há importação retroativa do incidente 003. O integrador persiste o último intervalo consultado e o vínculo entre evento, chamado e recuperação. Após uma interrupção consulta novamente eventos pendentes enquanto estiverem retidos no Zabbix. O ID de problema também aparece no título do chamado e o de recuperação no acompanhamento, permitindo reconciliar respostas perdidas. Preserve os marcadores no GLPI. A recuperação não altera o status para resolvido ou fechado. Se o chamado já estiver fechado, o integrador sinaliza a pendência nos logs e não o reabre.

- `./lab bridge-test` consulta o estado, a última sincronização e os dez vínculos mais recentes. Lista vazia antes do primeiro problema é esperada.
- No próximo problema real, confira em **Assistência → Chamados** um único registro para o ID do problema. Após a recuperação, confira um único acompanhamento nesse registro e revise o chamado antes do encerramento. Não é necessário induzir falhas.
- Diagnóstico com `docker compose -f bridge.yaml logs --tail 10` requer LAB_UID e LAB_GID. Prefira `docker logs --tail 10 infralab-chamados-sync-1`.
- Use `./lab bridge-stop` antes de desmontar as redes das fases 02 e 03 ou parar o GLPI. Retome com `./lab integrate`. Preserve o diretório privado `.bridge` junto com os backups dos volumes. Ele contém tokens, senha técnica e vínculos SQLite. Nunca o publique.

Use `./lab bridge-repair` no incidente 004 para conferir a conta técnica, atualizar somente a lista de métodos da função exclusiva e recriar apenas sync. O comando verifica logs, estado, horário do último ciclo e vínculos. O marcador /state/ok exige sucesso na leitura e no processamento dos eventos. Falhas de encerramento de sessão são avisos separados.

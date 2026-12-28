# Fase 05 · Backup e recuperação

Use o terminal do host com Python 3.12 ou posterior, Docker e Compose. O destino padrão é `backups/` neste diretório, com modo 700. Pacotes e manifestos têm modo 600 e ficam fora do Git. Reserve espaço para a área de captura sem compressão, o pacote compactado, os dumps extraídos e os volumes restaurados. As instâncias temporárias de PostgreSQL e MariaDB têm limite de 512 MiB e 0,75 CPU cada.

## Operação

Com os bancos das fases 03 e 04 ativos, execute neste diretório. Reserve uma janela sem uso do GLPI, sem manutenção de contas, sem rotação de credenciais e sem operações concorrentes com Compose.

```sh
./lab backup
./lab verify
./lab restore-test backups/ARQUIVO.tar.gz
```

O comando `backup` para somente os gravadores que estavam ativos. Para primeiro o integrador e depois GLPI, Grafana, Zabbix Web e Zabbix Server. Mantém Nginx, CoreDNS e os bancos em execução. Captura PostgreSQL com `pg_dumpall`, MariaDB com bloqueio de leitura durante o dump GLPI, SQLite pela API de backup e os volumes de Grafana e GLPI com as aplicações paradas. Uma parada forçada cancela a captura. A rotina tenta retomar os containers originais em ordem inversa mesmo em caso de falha. A compressão e o cálculo SHA-256 ocorrem após a retomada. O manifesto registra duração total, duração da janela de captura e retomada, tamanho e checksum.

O pacote inclui as configurações das fases 01 a 05, documentação, credenciais locais, estado SQLite e configuração do integrador. Inclui contas e privilégios MariaDB em SQL lógico gerado por `mariadb-dump --system=users --replace`, junto com a configuração protegida de healthcheck. Durante a janela, mantenha os bancos sem outros clientes de escrita e aguarde o fim das operações no GLPI. O integrador pode reconciliar operações que ficaram entre a gravação no GLPI e a gravação no SQLite ao retomar a coleta.

A retenção padrão mantém sete pacotes. Use `INFRALAB_BACKUP_KEEP=10 ./lab backup` para alterar a quantidade. Para outro destino, defina `INFRALAB_BACKUP_DIR` com um diretório privado. Guarde pacote e manifesto juntos e trate ambos como arquivos privados. O utilitário não agenda tarefas.

## Validação da restauração de dados

O teste exige o chamado 1 e o vínculo histórico do incidente 004. Em uma instalação nova, a ausência desses registros pode reprovar o teste mesmo com a importação concluída.

O comando `restore-test` verifica o manifesto antes da extração. Usa PostgreSQL 16.16 e MariaDB 11.4.14 em uma rede interna própria, sem portas publicadas. Importa PostgreSQL com `ON_ERROR_STOP=1` e desativa o login da role exclusiva criada para a inicialização. O MariaDB recebe o banco GLPI e o dump de contas por uma conta administrativa exclusiva, removida após a importação. Uma nova exportação confere contas, roles e privilégios. A senha recuperada da aplicação autentica a conta GLPI por TCP e permite consultar o chamado nº 1.

O teste verifica `PRAGMA integrity_check`, o vínculo `(15, 1, 16)` e arquivos dos volumes Grafana e GLPI. O pacote anterior permanece aceito para a validação de dados com importação somente do schema GLPI. Consulte o [incidente 006](../../docs/incidents/006.md) para os resultados desse pacote.

Cada execução identifica seus recursos temporários por um rótulo exclusivo. Ao sair com sucesso ou erro, o utilitário remove esses recursos e consulta novamente os três inventários Docker. O resultado esperado é zero containers, volumes e redes com o rótulo. Se o daemon estiver indisponível ou houver recursos remanescentes, o comando informa o rótulo e retorna falha. Se a execução for encerrada à força pelo sistema, consulte esses inventários pelo rótulo `infralab.fase05` antes de remover qualquer recurso.

## Reconstrução integral em outro host

Use um host Linux com Docker, Compose, iproute2, curl e Python 3.12 ou posterior. Consulte as [limitações da recuperação](../../PROGRESS.md). O Docker do destino deve estar livre de projetos e volumes do InfraLab, com as portas locais 8080, 8081, 8082 e 3000 disponíveis. Transfira por meio privado o utilitário `lab`, um pacote do formato 2 e seu manifesto `.tar.json`. Preserve o modo 600 dos dois arquivos. Execute com o Docker local e indique um diretório de projeto que ainda não exista.

```sh
./lab reconstruct backups/ARQUIVO.tar.gz /caminho/InfraLab
```

O comando verifica o pacote, restaura o projeto e recria a Fase 02 com a verificação de sobreposição de rede existente. Prepara os volumes dos projetos Compose, carrega os bancos com instâncias auxiliares e restaura os arquivos persistentes antes de iniciar as aplicações. Usa as configurações e contas recuperadas e valida as fases 03 e 04 pelos comandos existentes. Ao final inicia o integrador com o estado recuperado e exige um ciclo saudável. A pilha fica acessível nas portas locais habituais. A reconstrução deixa o projeto e os volumes de destino disponíveis para diagnóstico se uma etapa falhar. Use `ps` e os logs das fases para localizar a falha.

## Evidência operacional

Em 27/12/2026, o teste confirmou backup de 40.372.860 bytes em 5,99 s com SHA-256 validado. A restauração isolada em 30,65 s confirmou chamado GLPI nº 1, integridade SQLite, vínculo `(15, 1, 16)` e arquivos persistentes.

O formato 2 foi validado com backup de 39.575.585 bytes em 13,10 s e janela de manutenção de 10,01 s. As duas restaurações isoladas do mesmo pacote levaram 24,11 s e [64,37 s](../../docs/evidence/backup-restore.png), incluindo a limpeza. Contas e privilégios MariaDB foram conferidos por nova exportação. Não restaram containers, volumes ou redes temporários. A reconstrução integral em outro host permanece sem validação operacional.

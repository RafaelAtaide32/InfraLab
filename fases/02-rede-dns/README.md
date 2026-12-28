# Fase 02 · Rede interna e DNS

O [Compose complementar](dns.yaml) reutiliza o projeto da Fase 01. O Nginx mantém a rede original e recebe o IP fixo `172.29.240.10` na bridge interna `infralab-interna`. O [CoreDNS 1.15.0](https://github.com/coredns/coredns/releases/tag/v1.15.0) atende a [zona infralab.test](config/db.infralab.test) em `172.29.240.2`, sem publicar a porta 53. Os dois endereços são declarados no Compose para persistir em reinícios e recriações. Somente o cliente temporário recebe o arquivo de resolução do laboratório.

Execute na raiz do projeto com Python 3, iproute2, Docker Compose e curl disponíveis no host.

```sh
cd fases/02-rede-dns
./lab up
./lab test
```

O comando `up` compara `172.29.240.0/24` com as redes Docker e rotas IPv4 específicas antes de aplicar o Compose. Se houver conflito, ajuste a sub-rede e os IPs em `dns.yaml`, `config/db.infralab.test` e `resolv.conf` e incremente o serial da zona. Atualize também os endereços em `../03-monitoramento/lab`, `../03-monitoramento/probe` e a faixa permitida em `../04-glpi/provision.php` antes da primeira instalação. A integração inicial pode recriar o Nginx e interromper brevemente o acesso local.

O teste consulta o registro A de `web.infralab.test`, verifica o IP e acessa a página pelo nome com BusyBox descartável. Confira HTTP 200 no cliente e no host e os valores de CPU e RAM em `stats`.

Use `./lab ps` para consultar o estado, `./lab stop` para parar ambos os serviços e `./lab up` para recuperá-los. Após reiniciar o host, a inicialização é manual. Use `./lab down` para remover os containers e redes do projeto, mantendo as imagens. Para operar a integração, use sempre o comando `lab`, pois o Compose isolado da Fase 01 pode remover a conexão do Nginx com a rede interna.

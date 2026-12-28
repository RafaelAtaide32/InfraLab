# Fase 01 · Administração de um serviço HTTP

Use o terminal do host, com Docker e Compose disponíveis e acesso ao daemon. Execute os comandos a partir deste diretório.

## Preparação

```sh
ss -H -ltn 'sport = :8080'
docker compose config --quiet
```

A primeira verificação lista sockets TCP em escuta na porta 8080. A segunda valida o arquivo Compose e termina em silêncio quando ele é válido. Resolva eventuais erros ou conflitos antes de iniciar.

## Inicialização

```sh
docker compose up -d
```

O Compose cria o serviço em segundo plano e baixa a imagem caso ela ainda esteja ausente.

## Verificação operacional

```sh
docker compose ps
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:8080/
docker compose logs --tail 20 nginx
```

O estado esperado é um container em execução, resposta HTTP 200 e uma entrada da requisição nos logs.

## Parada, recuperação e remoção

- Use `docker compose stop` para parar mantendo o container.
- Use `docker compose up -d` para retomar o serviço. Após uma correção no Compose, valide o arquivo antes de reaplicá-lo e repita a verificação operacional.
- Use `docker compose down` para remover o container e a rede do projeto. A imagem fica disponível localmente para a próxima execução.

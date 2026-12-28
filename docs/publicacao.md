# Publicação

Serve qualquer servidor Linux com Docker, como uma VPS com 2 vCPU e 4 GB. Prefira data center no Brasil.

1. Aponte o domínio (registro A) para o IP do servidor e libere as portas 80 e 443.
2. Envie o projeto para o servidor e crie o `.env`:

   ```bash
   cp .env.example .env && chmod 600 .env
   openssl rand -hex 24   # uma para cada senha do banco
   openssl rand -hex 32   # JWT_SECRET e BACKUP_PASSPHRASE
   docker build -t alento-api backend && docker run --rm alento-api python -m app.cli generate-key   # MASTER_KEYS
   ```

3. **Guarde `MASTER_KEYS` e `BACKUP_PASSPHRASE` fora do servidor**, em um cofre de senhas. Sem elas, os prontuários e os backups não podem ser abertos por ninguém.
4. Suba tudo. O HTTPS é emitido sozinho:

   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml exec api python -m app.cli create-platform-admin --email voce@seudominio.com.br --name "Seu Nome"
   ```

5. Entre em `/entrar` com esse acesso, revise os preços dos planos e crie uma clínica de teste.

O endereço muda para `https://DOMAIN` sozinho. O sistema não inicia em produção com as chaves de desenvolvimento.

## Backup

O serviço `backup` gera um arquivo cifrado ao iniciar e depois a cada 24 horas, no volume `backups`, e apaga os que passam de `BACKUP_KEEP_DAYS`. **Esse volume fica no mesmo servidor.** Copie os arquivos todo dia para outro lugar, por exemplo com `rclone` para um bucket privado.

Teste a restauração pelo menos a cada três meses, em um banco vazio criado pelo `init-roles.sh`:

```bash
export BACKUP_PASSPHRASE=... RESTORE_DATABASE_URL=postgresql://alento_owner:SENHA@HOST:5432/alento
infra/restore.sh alento-20270101T030000Z.dump.enc
```

## Atualizar

```bash
git pull && docker compose -f docker-compose.prod.yml up -d --build
```

As migrations rodam antes da nova versão da API. Faça um backup antes: `docker compose -f docker-compose.prod.yml run --rm backup once`.

## Trocar a chave mestra

1. Gere a nova chave com outro identificador e coloque na frente: `MASTER_KEYS=k2:NOVA,k1:ANTIGA`. Reinicie `api` e `worker`.
2. Rode `docker compose -f docker-compose.prod.yml exec api python -m app.cli rotate-keys`.
3. Remova a antiga do `.env` e reinicie. Mantenha uma cópia dela enquanto existirem backups anteriores à troca.

## Logs e crescimento

Os logs saem em JSON, com código da requisição e sem dados de pacientes: `docker compose -f docker-compose.prod.yml logs api`. Monitore `/api/health`.

Para crescer, mova o banco para um PostgreSQL gerenciado (mude `DATABASE_URL` e `DATABASE_OWNER_URL`, e crie os dois papéis do `init-roles.sh`) e aumente as instâncias de `api` e `web`. Nada fica guardado em memória entre requisições.

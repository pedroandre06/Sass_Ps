# Alento

SaaS de gestão para psicólogos, psicólogas e clínicas: agenda, lembretes, financeiro, prontuário protegido, portal do paciente e assinaturas.

> "Alento" é um nome provisório. Antes de vender, confira se a marca e o domínio estão livres (INPI e registro.br).

## Rodar no seu computador

Precisa do Docker Desktop.

```bash
docker compose up --build
```

| Endereço | O que é |
| --- | --- |
| http://localhost:3000 | Sistema |
| http://localhost:8025 | Caixa de e-mails de teste (convites, senhas, lembretes) |
| http://localhost:8000/api/docs | Documentação da API |

O sistema começa vazio, sem dados fictícios. Crie sua conta em **Criar conta**.

Para abrir o painel da plataforma (o seu, como dono do SaaS), crie o acesso e entre por `/entrar`:

```bash
docker compose exec api python -m app.cli create-platform-admin --email voce@exemplo.com --name "Seu Nome"
```

### Sem Docker

Precisa de PostgreSQL 16, Python 3.13 e Node 22.

```bash
# banco (uma vez)
psql -U postgres -c "create role alento_owner login password 'owner'" \
  -c "create role alento_app login password 'app'" \
  -c "create database alento owner alento_owner" \
  -c "create database alento_test owner alento_owner"

# API, em um terminal
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload

# lembretes e sincronizações, em outro terminal
python -m app.worker

# telas, em outro terminal
cd frontend && npm ci && npm run dev
```

### Testes

```bash
cd backend
export DATABASE_URL=postgresql+psycopg://alento_app:app@localhost:5432/alento_test
export DATABASE_OWNER_URL=postgresql+psycopg://alento_owner:owner@localhost:5432/alento_test
pytest
```

Os testes usam um PostgreSQL de verdade e apagam o banco `alento_test` a cada execução.

## Documentação

- [Arquitetura](docs/arquitetura.md): pastas, decisões e regras de negócio
- [Interface](docs/interface.md): temas, telas de acesso, painel e modo privacidade
- [Banco de dados](docs/banco-de-dados.md): tabelas e relacionamentos
- [Integrações](docs/integracoes.md): WhatsApp, e-mail, Mercado Pago, Stripe e Google Calendar
- [Publicação](docs/publicacao.md): servidor, backup, atualização e troca de chaves
- [Segurança e LGPD](docs/seguranca-e-lgpd.md): o que o sistema faz e o que depende de você

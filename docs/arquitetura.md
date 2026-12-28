# Arquitetura

```
Navegador ── HTTPS ── Caddy ─┬─ /api/*  → FastAPI (api)  ─┐
                             └─ demais  → Next.js (web)   ├─ PostgreSQL
                               Worker (lembretes, Google) ┘
```

Navegador e API ficam no mesmo endereço, então a sessão usa cookies `httpOnly` e não há CORS.

## Pastas

```
backend/
  app/api/        rotas por módulo (auth, patients, appointments, finance, records, portal, billing, webhooks...)
  app/services/   regras de negócio (agenda, lembretes, indicadores, gateways, relatórios)
  app/core/       configuração, sessão do banco, criptografia, permissões, logs
  app/models.py   modelo relacional
  app/worker.py   tarefas em segundo plano
  app/cli.py      comandos administrativos
  alembic/        migrations
  tests/          testes com PostgreSQL real
frontend/
  app/(app)/      telas da equipe
  app/portal/     portal do paciente
  app/plataforma/ painel do dono do SaaS
  components/     componentes visuais
  lib/            cliente da API, formatação e hooks
infra/            Caddy, backup, restauração e criação do banco
```

Temas, telas de acesso e painel estão descritos em [Interface](interface.md).

## Decisões

**Separação entre clínicas.** Todas usam o mesmo banco, com `clinic_id` em cada tabela e Row Level Security no PostgreSQL. A API informa a clínica no início de cada transação e se conecta com um papel que obedece às políticas. Se uma consulta esquecer o filtro, o banco não devolve linhas de outra clínica. Login, webhooks, worker e painel da plataforma usam um modo de sistema explícito.

**Conflito de horário.** Uma restrição de exclusão no banco impede duas sessões sobrepostas do mesmo profissional, mesmo com pedidos simultâneos.

**Prontuário.** Cada registro pertence a quem o escreveu. Trocar o profissional responsável não entrega os registros antigos: o autor precisa autorizar.

**Fila de lembretes.** Fica no próprio PostgreSQL. Uma chave única por sessão, horário e canal impede envio repetido. É possível rodar mais de um worker.

## Permissões

| | Administração | Psicólogo | Recepção | Paciente |
| --- | --- | --- | --- | --- |
| Pacientes e agenda | Todos | Só os seus | Todos | Só o próprio |
| Prontuário | Só se for o autor ou autorizado | Só os seus ou autorizados | Não | Pede ao profissional |
| Cobranças | Todas | Só as suas | Registra, sem ver faturamento | Só as próprias |
| Relatórios | Clínica toda | Só os seus | Não | Não |
| Equipe, integrações, assinatura, auditoria | Sim | Não | Não | Não |

## Regras que valem conhecer

- **Faturamento** é a soma do que foi pago, na data do pagamento.
- **Atrasado** é calculado: cobrança pendente com vencimento anterior a hoje. O vencimento é o dia da sessão.
- Cancelar uma sessão cancela a cobrança em aberto. Se já estava paga, o sistema avisa para revisar.
- Faltas só geram cobrança se a opção estiver ligada em Configurações.
- Lembrete de pagamento só sai para sessões marcadas como realizadas (ou faltas cobradas).
- Repetição mensal mantém o dia da semana, por exemplo "2ª terça-feira".
- Assinatura vencida tem 5 dias de tolerância. Depois, a conta fica só para consulta e exportação.
- Rebaixar o plano só é possível se o uso atual couber nele.

# Banco de dados

PostgreSQL 16. Valores em centavos, datas e horas em UTC, exibidas no fuso da clínica.

```mermaid
erDiagram
  PLANS ||--o{ SUBSCRIPTIONS : define
  CLINICS ||--|| SUBSCRIPTIONS : assina
  CLINICS ||--o{ USERS : tem
  USERS ||--o| PROFESSIONALS : "atende como"
  PATIENTS ||--o| USERS : "acessa o portal como"
  PROFESSIONALS ||--o{ PATIENTS : "é responsável por"
  PATIENTS ||--o{ APPOINTMENTS : agenda
  PROFESSIONALS ||--o{ APPOINTMENTS : atende
  APPOINTMENTS ||--|| PAYMENTS : gera
  APPOINTMENTS ||--o{ APPOINTMENT_EVENTS : registra
  APPOINTMENTS ||--o{ CHANGE_REQUESTS : recebe
  APPOINTMENTS ||--o{ REMINDER_MESSAGES : dispara
  CLINICS ||--o{ REMINDER_RULES : configura
  PATIENTS ||--o{ CONSENTS : autoriza
  PATIENTS ||--o{ RECORD_ENTRIES : possui
  PROFESSIONALS ||--o{ RECORD_ENTRIES : escreve
  RECORD_ENTRIES ||--|{ RECORD_VERSIONS : versiona
  PATIENTS ||--o{ RECORD_GRANTS : "leitura autorizada"
```

Outras tabelas: `refresh_sessions`, `one_time_tokens`, `notifications`, `integrations`, `audit_logs`, `webhook_events` e `rate_limits`.

**Campos cifrados:** `patients.cpf`, `patients.address`, `patients.admin_notes`, `record_versions.content`, `integrations.config`, `users.totp_secret`, `professionals.google_tokens`. O CPF tem também um hash com chave (`cpf_index`), usado na busca e para evitar duplicidade.

**Só inserção:** a API não consegue alterar nem apagar `audit_logs`, `consents`, `record_versions` e `appointment_events` diretamente. As versões saem junto do registro quando o autor o elimina após o prazo de guarda.

Para mudar o modelo, edite `app/models.py` e gere a migration:

```bash
alembic revision --autogenerate --rev-id 0003 -m "descricao"
```

Tabela nova com dados de clínica precisa de `clinic_id`, da política `tenant` e das permissões do papel da API. Copie o padrão de `0002_isolamento_e_planos.py`.

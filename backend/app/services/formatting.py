from datetime import date, datetime


def brl(cents: int) -> str:
    return "R$ " + f"{cents / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def br_date(value: date | datetime | None) -> str:
    return value.strftime("%d/%m/%Y") if value else ""


STATUS = {"scheduled": "Agendada", "completed": "Realizada", "canceled": "Cancelada", "no_show": "Falta"}
PAYMENT_STATUS = {"pending": "Pendente", "paid": "Pago", "overdue": "Atrasado", "canceled": "Cancelado",
                  "refunded": "Reembolsado", "waived": "Isento"}
METHODS = {"pix": "PIX", "cash": "Dinheiro", "credit_card": "Cartão de crédito", "debit_card": "Cartão de débito",
           "transfer": "Transferência"}
MODALITY = {"in_person": "Presencial", "online": "Online"}

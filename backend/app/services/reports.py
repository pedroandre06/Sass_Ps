import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session
from xml.sax.saxutils import escape

from app.models import Clinic, Payment, Professional
from app.services import stats
from app.services.formatting import METHODS, PAYMENT_STATUS, br_date, brl
from app.services.views import payment_status

INK, TEAL, LINE, PALE = "#17303B", "#1C5D73", "#D5DFE3", "#EEF3F5"


def build(db: Session, clinic: Clinic, start: date, end: date, today: date, professional_id=None) -> dict:
    profs = db.scalars(select(Professional).where(Professional.clinic_id == clinic.id)).all()
    if professional_id:
        profs = [p for p in profs if p.id == professional_id]
    by_prof = []
    for p in profs:
        s = stats.sessions(db, clinic, start, end, p.id)
        by_prof.append({"id": p.id, "name": p.user.name, "crp": p.crp, "sessions": s,
                        "received_cents": stats.received(db, clinic, start, end, p.id),
                        "active_patients": stats.patients(db, clinic, start, end, p.id)["active"]})
    by_prof.sort(key=lambda r: -r["received_cents"])
    return {"start": start, "end": end,
            "received_cents": stats.received(db, clinic, start, end, professional_id),
            "year_cents": stats.received(db, clinic, date(end.year, 1, 1), date(end.year, 12, 31), professional_id),
            "year": end.year,
            "open": stats.open_amounts(db, clinic, today, professional_id),
            "sessions": stats.sessions(db, clinic, start, end, professional_id),
            "patients": stats.patients(db, clinic, start, end, professional_id),
            "months": stats.monthly_series(db, clinic, start, end, professional_id), "professionals": by_prof}


def payments_in(db: Session, clinic: Clinic, start: date, end: date, professional_id=None) -> list[Payment]:
    stmt = select(Payment).where(Payment.clinic_id == clinic.id, Payment.due_date.between(start, end))
    if professional_id:
        stmt = stmt.where(Payment.professional_id == professional_id)
    return list(db.scalars(stmt.order_by(Payment.due_date)))


def _summary(r: dict) -> list[tuple[str, str]]:
    s, p, o = r["sessions"], r["patients"], r["open"]
    rate = f"{s['attendance_rate']:.1f}%".replace(".", ",") if s["attendance_rate"] is not None else "Sem dados"
    return [("Recebido no período", brl(r["received_cents"])), (f"Recebido em {r['year']}", brl(r["year_cents"])),
            ("Em aberto até hoje", brl(o["due_cents"])), ("Desse valor, em atraso", brl(o["overdue_cents"])),
            ("Sessões realizadas", str(s["completed"])), ("Sessões canceladas", str(s["canceled"])),
            ("Faltas", str(s["no_show"])), ("Taxa de comparecimento", rate),
            ("Pacientes ativos hoje", str(p["active"])), ("Pacientes novos no período", str(p["new"]))]


def _month(value: str) -> str:
    return f"{value[5:]}/{value[:4]}"


def to_pdf(clinic: Clinic, r: dict, generated: date) -> bytes:
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"Relatório {clinic.name}", author=clinic.name)
    title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=18, leading=23, textColor=INK)
    head = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=16, spaceAfter=6, textColor=INK)
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=13, textColor="#4A626D")
    cell = ParagraphStyle("c", fontName="Helvetica", fontSize=9, leading=11.5, textColor=INK)

    def table(rows, widths):
        t = Table(rows, colWidths=[w * mm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
            ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("BACKGROUND", (0, 0), (-1, 0), PALE),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        return t

    months = [["Mês", "Recebido", "Pendente", "Realizadas", "Canceladas", "Faltas", "Novos"]] + [
        [_month(m["month"]), brl(m["received_cents"]), brl(m["pending_cents"]), m["completed"], m["canceled"], m["no_show"],
         m["new_patients"]] for m in r["months"]]
    profs = [["Profissional", "CRP", "Recebido", "Realizadas", "Faltas", "Pacientes"]] + [
        [Paragraph(escape(p["name"]), cell), p["crp"], brl(p["received_cents"]), p["sessions"]["completed"],
         p["sessions"]["no_show"], p["active_patients"]] for p in r["professionals"]]
    footer = lambda c, d: (c.setFont("Helvetica", 8), c.setFillColor(colors.HexColor("#5B727D")),  # noqa: E731
                           c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {d.page}"))
    doc.build([
        Paragraph(escape(clinic.name), title),
        Paragraph(f"Relatório de {br_date(r['start'])} a {br_date(r['end'])}. Gerado em {br_date(generated)}.", body),
        Paragraph("Resumo", head), table([["Indicador", "Valor"], *_summary(r)], [110, 64]),
        Paragraph("Mês a mês", head), table(months, [22, 34, 34, 22, 23, 18, 21]),
        Paragraph("Por profissional", head), table(profs, [56, 26, 34, 20, 18, 20]), Spacer(1, 10),
        Paragraph("Recebido considera a data do pagamento. Pendente considera o vencimento, que é a data da sessão.", body),
    ], onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def to_xlsx(clinic: Clinic, r: dict, payments: list[Payment], today: date) -> bytes:
    wb = Workbook()

    def sheet(title: str, header: list[str], rows: list[list], money=(), dates=(), widths=None):
        ws = wb.active if wb.active.title == "Sheet" else wb.create_sheet()
        ws.title = title
        ws.append(header)
        for row in rows:
            ws.append(row)
            for c in ws[ws.max_row]:
                if isinstance(c.value, str):
                    c.data_type = "s"  # um nome começando com "=" não pode virar fórmula
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=TEAL[1:])
            c.alignment = Alignment(vertical="center")
        for col in money:
            for c in ws[get_column_letter(col)][1:]:
                c.number_format = '"R$" #,##0.00'
        for col in dates:
            for c in ws[get_column_letter(col)][1:]:
                c.number_format = "dd/mm/yyyy"
        for i, w in enumerate(widths or [22] * len(header), 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions

    s, p, o = r["sessions"], r["patients"], r["open"]
    summary = [["Consultório", clinic.name], ["Início", r["start"]], ["Fim", r["end"]], ["Recebido no período", r["received_cents"] / 100],
               [f"Recebido em {r['year']}", r["year_cents"] / 100], ["Em aberto até hoje", o["due_cents"] / 100],
               ["Em atraso", o["overdue_cents"] / 100], ["Sessões realizadas", s["completed"]], ["Sessões canceladas", s["canceled"]],
               ["Faltas", s["no_show"]], ["Taxa de comparecimento", s["attendance_rate"] / 100 if s["attendance_rate"] is not None else None],
               ["Pacientes ativos hoje", p["active"]], ["Pacientes novos no período", p["new"]]]
    sheet("Resumo", ["Indicador", "Valor"], summary, widths=[32, 26])
    ws = wb["Resumo"]
    for row in (3, 4):
        ws[f"B{row}"].number_format = "dd/mm/yyyy"
    for row in (5, 6, 7, 8):
        ws[f"B{row}"].number_format = '"R$" #,##0.00'
    ws["B12"].number_format = "0.0%"
    for c in ws["B"]:
        c.alignment = Alignment(horizontal="left")
    sheet("Mês a mês", ["Mês", "Recebido", "Pendente", "Realizadas", "Canceladas", "Faltas", "Pacientes novos"],
          [[_month(m["month"]), m["received_cents"] / 100, m["pending_cents"] / 100, m["completed"], m["canceled"], m["no_show"],
            m["new_patients"]] for m in r["months"]], money=(2, 3), widths=[12, 16, 16, 12, 12, 10, 17])
    sheet("Profissionais", ["Profissional", "CRP", "Recebido", "Realizadas", "Canceladas", "Faltas", "Pacientes ativos"],
          [[x["name"], x["crp"], x["received_cents"] / 100, x["sessions"]["completed"], x["sessions"]["canceled"],
            x["sessions"]["no_show"], x["active_patients"]] for x in r["professionals"]], money=(3,), widths=[34, 14, 16, 12, 12, 10, 17])
    sheet("Pagamentos", ["Vencimento", "Paciente", "Profissional", "Valor", "Situação", "Forma", "Pago em", "Observações"],
          [[x.due_date, x.appointment.patient.full_name, x.appointment.professional.user.name, x.amount_cents / 100,
            PAYMENT_STATUS[payment_status(x, today)], METHODS.get(x.method, ""), x.paid_on, x.notes or ""] for x in payments],
          money=(4,), dates=(1, 7), widths=[13, 34, 30, 14, 14, 20, 13, 40])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

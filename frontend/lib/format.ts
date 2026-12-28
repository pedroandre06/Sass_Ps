/** A API devolve horários no fuso da clínica; lemos a hora local direto do texto ISO. */
export const ymd = (iso: string) => iso.slice(0, 10);
export const hm = (iso: string) => iso.slice(11, 16);
export const minutes = (iso: string) => Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16));
export const toHm = (total: number) => `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;

const utc = (day: string) => new Date(`${day}T12:00:00Z`);
export const addDays = (day: string, n: number) => {
  const d = utc(day);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};
export const addMonths = (day: string, n: number) => {
  const d = new Date(Date.UTC(Number(day.slice(0, 4)), Number(day.slice(5, 7)) - 1 + n, 1, 12));
  return d.toISOString().slice(0, 10);
};
/** 0 = segunda-feira */
export const weekday = (day: string) => (utc(day).getUTCDay() + 6) % 7;
export const monday = (day: string) => addDays(day, -weekday(day));
export const monthEnd = (day: string) => addDays(addMonths(day, 1), -1);

const fmt = (options: Intl.DateTimeFormatOptions) => {
  const f = new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC", ...options });
  return (day: string) => f.format(utc(day.slice(0, 10)));
};
export const date = fmt({ day: "2-digit", month: "2-digit", year: "numeric" });
export const dayMonth = fmt({ day: "2-digit", month: "2-digit" });
export const longDay = fmt({ weekday: "long", day: "numeric", month: "long" });
export const shortDay = fmt({ weekday: "short", day: "2-digit", month: "2-digit" });
export const monthName = fmt({ month: "long", year: "numeric" });
export const monthShort = (month: string) => fmt({ month: "short" })(`${month}-01`).replace(".", "");
export const WEEKDAYS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
export const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
/** Momentos gravados em UTC (criação, último acesso), no fuso do navegador. */
export const moment = (iso: string) => new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(new Date(iso));

const money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const whole = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
export const brl = (cents: number) => money.format(cents / 100);
export const brlShort = (cents: number) => whole.format(cents / 100);
export const percent = (v: number | null | undefined) => (v == null ? "–" : `${v.toLocaleString("pt-BR")}%`);

export const digits = (v: string) => v.replace(/\D/g, "");
export function phone(value?: string | null): string {
  let d = digits(value ?? "");
  if (d.length >= 12 && d.startsWith("55")) d = d.slice(2);
  if (d.length < 3) return d;
  const cut = d.length > 10 ? 7 : 6;
  return `(${d.slice(0, 2)}) ${d.slice(2, cut)}${d.length > cut ? `-${d.slice(cut, 11)}` : ""}`;
}
export const cpf = (value?: string | null) =>
  digits(value ?? "").slice(0, 11).replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2");

export const STATUS: Record<string, string> = { scheduled: "Agendada", completed: "Realizada", canceled: "Cancelada", no_show: "Falta" };
export const PAYMENT: Record<string, string> = { pending: "Pendente", paid: "Pago", overdue: "Atrasado", canceled: "Cancelado", refunded: "Reembolsado", waived: "Isento" };
export const METHOD: Record<string, string> = { pix: "PIX", cash: "Dinheiro", credit_card: "Cartão de crédito", debit_card: "Cartão de débito", transfer: "Transferência" };
export const MODALITY: Record<string, string> = { in_person: "Presencial", online: "Online" };
export const FREQUENCY: Record<string, string> = { weekly: "Semanal", biweekly: "Quinzenal", monthly: "Mensal", sporadic: "Avulsa" };
export const ROLE: Record<string, string> = { admin: "Administração", psychologist: "Psicólogo(a)", receptionist: "Recepção" };
export const RECORD: Record<string, string> = { anamnesis: "Anamnese", evolution: "Evolução", plan: "Plano de trabalho", referral: "Encaminhamento", closing: "Encerramento" };
export const GATEWAY: Record<string, string> = { mercadopago: "Mercado Pago", stripe: "Stripe" };

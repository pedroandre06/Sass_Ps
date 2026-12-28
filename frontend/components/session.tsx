"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { METHOD, MODALITY, brl, capital, date, dayMonth, hm, longDay, ymd } from "@/lib/format";
import { useAction, useApi, useDebounced, useMe, useProfessionals, type Appt } from "@/lib/hooks";
import { useToast } from "./toast";
import { Badge, Button, Confirm, Field, Input, Loading, Modal, MoneyInput, Notice, PaymentBadge, Segmented, Select, SessionBadge, Textarea } from "./ui";

const DURATIONS = [30, 40, 45, 50, 60, 75, 80, 90, 100, 120];
const DurationSelect = ({ value, onChange, ...p }: { value: number; onChange: (n: number) => void }) => (
  <Select {...p} value={value} onChange={(e) => onChange(Number(e.target.value))}>
    {[...new Set([...DURATIONS, value])].sort((a, b) => a - b).map((d) => <option key={d} value={d}>{d} min</option>)}
  </Select>
);

export function PatientPicker({ value, onPick, ...rest }: { value?: { id: string; name: string } | null; onPick: (p: any | null) => void }) {
  const [text, setText] = useState(""), [open, setOpen] = useState(false);
  const term = useDebounced(text.trim());
  const q = useApi(open && !value ? "/patients" : null, { search: term, status: "active", size: 8 });
  if (value) return <div className="flex min-h-10 items-center justify-between rounded-lg border border-line bg-mist px-3"><span className="truncate font-medium">{value.name}</span><button type="button" className="text-brand hover:underline" onClick={() => { onPick(null); setOpen(true); }}>Trocar</button></div>;
  return (
    <div className="relative" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <Input {...rest} type="search" autoComplete="off" placeholder="Digite o nome" value={text} onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true); }} />
      {open && (
        <ul className="absolute z-10 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-line bg-paper py-1 shadow-lg">
          {!q.data && <li className="px-3 py-2 text-soft">Buscando…</li>}
          {q.data?.items.length === 0 && <li className="px-3 py-2 text-soft">Nenhum paciente ativo encontrado.</li>}
          {q.data?.items.map((p: any) => <li key={p.id}><button type="button" className="w-full px-3 py-2 text-left hover:bg-mist focus:bg-mist" onClick={() => { onPick(p); setOpen(false); }}>{p.full_name}<span className="block text-sm text-soft">{p.professional.name}</span></button></li>)}
        </ul>
      )}
    </div>
  );
}

/** Novo agendamento, com recorrência e tratamento de conflitos. */
export function BookModal({ onClose, day, start, patient: initial, professionalId }: { onClose: () => void; day?: string; start?: string; patient?: any; professionalId?: string }) {
  const { data: me } = useMe();
  const { data: profs } = useProfessionals();
  const toast = useToast();
  const [patient, setPatient] = useState<any>(initial ?? null);
  const [f, setF] = useState({
    professional_id: professionalId ?? initial?.professional.id ?? me!.professional_id ?? "", day: day ?? me!.clinic.today, start: start ?? "09:00",
    duration: me!.clinic.default_duration, modality: "in_person" as "in_person" | "online", meeting_url: "",
    price_cents: initial?.price_cents || me!.clinic.default_price_cents, recurrence: "none", count: 12, notes: "",
  });
  const set = (v: Partial<typeof f>) => setF((s) => ({ ...s, ...v }));
  const [ask, setAsk] = useState<{ code: string; message: string; conflicts: string[]; sent: object } | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useAction((extra: object) => api.post("/appointments", { ...f, ...extra, patient_id: patient?.id, meeting_url: f.meeting_url || null, notes: f.notes || null, count: f.recurrence === "none" ? 1 : f.count }), {
    onDone: (r) => { toast(r.created > 1 ? `${r.created} sessões agendadas${r.skipped ? `, ${r.skipped} puladas por conflito` : ""}.` : "Sessão agendada."); onClose(); },
    onError: (e, extra) => {
      setErrors(e.fields);
      if (e.code === "outside_hours" || (e.code === "schedule_conflict" && f.recurrence !== "none" && e.data.conflicts?.length < f.count)) { setAsk({ code: e.code, message: e.message, conflicts: e.data.conflicts ?? [], sent: extra }); return true; }
    },
  });
  const pick = (p: any) => { setPatient(p); if (p) set({ professional_id: p.professional.id, price_cents: p.price_cents || me!.clinic.default_price_cents, recurrence: f.recurrence }); };

  if (ask) return (
    <Confirm title={ask.code === "outside_hours" ? "Fora do horário de atendimento" : "Algumas datas estão ocupadas"} action={ask.code === "outside_hours" ? "Agendar mesmo assim" : "Pular estas datas"} busy={save.isPending}
      onClose={() => setAsk(null)} onConfirm={() => save.mutate({ ...ask.sent, ...(ask.code === "outside_hours" ? { force_hours: true } : { skip_conflicts: true }) })}
      text={<><p>{ask.message}</p>{ask.conflicts.length > 0 && <ul className="nums mt-3 list-disc pl-5">{ask.conflicts.map((c) => <li key={c}>{c}</li>)}</ul>}</>} />
  );
  const locked = me!.role === "psychologist";
  return (
    <Modal title="Agendar sessão" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate({})}>Agendar</Button></>}>
      <div className="grid gap-4 sm:grid-cols-6">
        <Field label="Paciente" className="sm:col-span-6" error={errors.patient_id && "Escolha o paciente."}><PatientPicker value={patient && { id: patient.id, name: patient.full_name }} onPick={pick} /></Field>
        <Field label="Profissional" className="sm:col-span-6" error={errors.professional_id && "Escolha o profissional."}>
          <Select value={f.professional_id} disabled={locked} onChange={(e) => set({ professional_id: e.target.value })}><option value="">Escolha</option>{profs?.filter((p) => p.active).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>
        </Field>
        <Field label="Data" className="sm:col-span-2" error={errors.day}><Input type="date" value={f.day} onChange={(e) => set({ day: e.target.value })} /></Field>
        <Field label="Horário" className="sm:col-span-2" error={errors.start}><Input type="time" step={300} value={f.start} onChange={(e) => set({ start: e.target.value })} /></Field>
        <Field label="Duração" className="sm:col-span-2"><DurationSelect value={f.duration} onChange={(duration) => set({ duration })} /></Field>
        <Field label="Modalidade" className="sm:col-span-3"><Select value={f.modality} onChange={(e) => set({ modality: e.target.value as "online" })}><option value="in_person">Presencial</option><option value="online">Online</option></Select></Field>
        <Field label="Valor" className="sm:col-span-3"><MoneyInput value={f.price_cents} onChange={(price_cents) => set({ price_cents })} /></Field>
        {f.modality === "online" && <Field label="Link da sala" hint="O paciente vê este link no portal." className="sm:col-span-6" error={errors.meeting_url}><Input type="url" placeholder="https://" value={f.meeting_url} onChange={(e) => set({ meeting_url: e.target.value })} /></Field>}
        <Field label="Repetição" className="sm:col-span-3"><Select value={f.recurrence} onChange={(e) => set({ recurrence: e.target.value })}><option value="none">Não repetir</option><option value="weekly">Toda semana</option><option value="biweekly">A cada 15 dias</option><option value="monthly">Todo mês, no mesmo dia da semana</option></Select></Field>
        {f.recurrence !== "none" && <Field label="Quantas sessões" className="sm:col-span-3"><Input type="number" min={2} max={52} value={f.count} onChange={(e) => set({ count: Math.min(52, Number(e.target.value)) })} /></Field>}
        <Field label="Observação administrativa" hint="Visível para a recepção. Não escreva informações clínicas aqui." className="sm:col-span-6"><Textarea rows={2} value={f.notes} onChange={(e) => set({ notes: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

export function PaymentModal({ payment, onClose }: { payment: { id: string; amount_cents: number; status: string; method?: string | null; paid_on?: string | null; due_date?: string; notes?: string | null; patient: { name: string } }; onClose: () => void }) {
  const { data: me } = useMe();
  const base = payment.status === "overdue" || payment.status === "waived" ? "pending" : payment.status;
  const [f, setF] = useState({ status: base === "pending" ? "paid" : base, amount_cents: payment.amount_cents, method: payment.method ?? "pix", paid_on: payment.paid_on ?? me!.clinic.today, due_date: payment.due_date, notes: payment.notes ?? "" });
  const set = (v: Partial<typeof f>) => setF((s) => ({ ...s, ...v }));
  const save = useAction(() => api.put(`/payments/${payment.id}`, { ...f, notes: f.notes || null }), { done: "Pagamento atualizado.", onDone: onClose });
  const methods = [...new Set([...me!.clinic.payment_methods, f.method])];
  return (
    <Modal title={`Pagamento de ${payment.patient.name}`} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate()}>{f.status === "paid" ? "Registrar pagamento" : "Salvar"}</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Situação"><Select value={f.status} onChange={(e) => set({ status: e.target.value })}><option value="paid">Pago</option><option value="pending">Pendente</option><option value="canceled">Cancelado</option>{(base === "paid" || base === "refunded") && <option value="refunded">Reembolsado</option>}</Select></Field>
        <Field label="Valor"><MoneyInput value={f.amount_cents} onChange={(amount_cents) => set({ amount_cents })} /></Field>
        {f.status === "paid" && <>
          <Field label="Forma de pagamento"><Select value={f.method} onChange={(e) => set({ method: e.target.value })}>{methods.map((m) => <option key={m} value={m}>{METHOD[m]}</option>)}</Select></Field>
          <Field label="Data do pagamento"><Input type="date" max={me!.clinic.today} value={f.paid_on} onChange={(e) => set({ paid_on: e.target.value })} /></Field>
        </>}
        {f.status === "pending" && f.due_date && <Field label="Vencimento"><Input type="date" value={f.due_date} onChange={(e) => set({ due_date: e.target.value })} /></Field>}
        <Field label="Observações" className="sm:col-span-2"><Textarea rows={2} value={f.notes} onChange={(e) => set({ notes: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

const EVENTS: Record<string, string> = { created: "Agendada", rescheduled: "Reagendada", canceled: "Cancelada", completed: "Marcada como realizada", no_show: "Marcada como falta", scheduled: "Voltou para agendada" };

/** Detalhe da sessão: marcar presença, reagendar, cancelar, editar e registrar pagamento. */
export function SessionModal({ id, onClose, move }: { id: string; onClose: () => void; move?: { day: string; start: string } }) {
  const { data: a } = useApi<Appt & { events: any[] }>(`/appointments/${id}`);
  const [view, setView] = useState<"detail" | "move" | "cancel" | "edit" | "pay">(move ? "move" : "detail");
  const status = useAction((s: string) => api.post(`/appointments/${id}/status`, { status: s }), { done: "Sessão atualizada." });
  if (!a) return <Modal title="Sessão" onClose={onClose}><Loading /></Modal>;
  const back = () => (move ? onClose() : setView("detail"));
  if (view === "move") return <MoveModal a={a} to={move} onClose={back} onDone={onClose} />;
  if (view === "cancel") return <CancelModal a={a} onClose={back} onDone={onClose} />;
  if (view === "edit") return <EditModal a={a} onClose={back} />;
  if (view === "pay") return <PaymentModal payment={{ ...a.payment, patient: a.patient }} onClose={back} />;
  const started = Date.parse(a.starts_at) <= Date.now();
  return (
    <Modal title={a.patient.name} onClose={onClose} footer={a.status !== "canceled" ? <>
      {a.status === "scheduled" && <><Button variant="ghost" className="!text-bad" onClick={() => setView("cancel")}>Cancelar sessão</Button><Button variant="secondary" onClick={() => setView("move")}>Reagendar</Button></>}
      {started && a.status === "scheduled" && <><Button variant="secondary" busy={status.isPending} onClick={() => status.mutate("no_show")}>Marcar falta</Button><Button busy={status.isPending} onClick={() => status.mutate("completed")}>Marcar realizada</Button></>}
      {(a.status === "completed" || a.status === "no_show") && <><Button variant="ghost" busy={status.isPending} onClick={() => status.mutate("scheduled")}>Desfazer</Button><Button variant="secondary" busy={status.isPending} onClick={() => status.mutate(a.status === "completed" ? "no_show" : "completed")}>{a.status === "completed" ? "Mudar para falta" : "Mudar para realizada"}</Button></>}
    </> : <Button variant="secondary" busy={status.isPending} onClick={() => status.mutate("scheduled")}>Reativar sessão</Button>}>
      <div className="space-y-5">
        <div>
          <p className="font-display text-lg font-semibold">{capital(longDay(a.starts_at))}</p>
          <p className="nums text-soft">{hm(a.starts_at)} às {hm(a.ends_at)}, {MODALITY[a.modality].toLowerCase()}, com {a.professional.name}</p>
          <div className="mt-2.5 flex flex-wrap gap-2"><SessionBadge status={a.status} />{a.series_id && <Badge>Sessão recorrente</Badge>}</div>
        </div>
        {a.meeting_url && <a href={a.meeting_url} target="_blank" rel="noreferrer" className="block truncate font-medium text-brand underline">{a.meeting_url}</a>}
        {a.cancel_reason && <Notice tone="warn">Motivo do cancelamento: {a.cancel_reason}</Notice>}
        {a.notes && <p className="whitespace-pre-line">{a.notes}</p>}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-mist px-4 py-3">
          <span className="nums flex items-center gap-3"><b className="font-semibold">{brl(a.payment.amount_cents)}</b><PaymentBadge status={a.payment.status === "pending" && !a.payment.amount_cents ? "waived" : a.payment.status} /></span>
          <button type="button" onClick={() => setView("pay")} className="font-medium text-brand hover:underline">{a.payment.status === "pending" ? "Registrar pagamento" : "Editar pagamento"}</button>
        </div>
        {a.status === "canceled" && a.payment.status === "paid" && <Notice tone="warn">Esta sessão foi cancelada depois de paga. Registre o reembolso ou combine um crédito com o paciente.</Notice>}
        <div className="flex flex-wrap gap-x-5 gap-y-1">
          <a href={`/pacientes/${a.patient.id}`} className="font-medium text-brand hover:underline">Abrir cadastro do paciente</a>
          {a.status !== "canceled" && <button type="button" onClick={() => setView("edit")} className="font-medium text-brand hover:underline">Editar modalidade, valor e observação</button>}
        </div>
        <details><summary className="text-soft">Histórico da sessão</summary>
          <ul className="nums mt-2 space-y-1 text-soft">{a.events.map((e, i) => <li key={i}>{date(e.at)} às {hm(e.at)}: {EVENTS[e.kind] ?? e.kind}{e.by && ` por ${e.by}`}</li>)}</ul>
        </details>
      </div>
    </Modal>
  );
}

const ScopeChoice = ({ value, onChange }: { value: "one" | "following"; onChange: (v: "one" | "following") => void }) => (
  <Segmented label="Quais sessões" value={value} onChange={onChange} options={[["one", "Só esta"], ["following", "Esta e as próximas"]]} />
);

function MoveModal({ a, to, onClose, onDone }: { a: Appt; to?: { day: string; start: string }; onClose: () => void; onDone: () => void }) {
  const [day, setDay] = useState(to?.day ?? ymd(a.starts_at)), [start, setStart] = useState(to?.start ?? hm(a.starts_at)), [duration, setDuration] = useState(a.duration);
  const [scope, setScope] = useState<"one" | "following">("one"), [outside, setOutside] = useState(false);
  const save = useAction((force_hours: boolean) => api.post(`/appointments/${a.id}/reschedule`, { day, start, duration, scope, force_hours }), {
    done: (r) => (r.moved > 1 ? `${r.moved} sessões reagendadas.` : "Sessão reagendada."), onDone,
    onError: (e) => { if (e.code === "outside_hours") { setOutside(true); return true; } },
  });
  return (
    <Modal title={`Reagendar ${a.patient.name}`} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate(outside)}>{outside ? "Reagendar mesmo assim" : "Reagendar"}</Button></>}>
      <div className="space-y-4">
        <p className="nums text-soft">Hoje marcada para {shortDate(a.starts_at)} às {hm(a.starts_at)}.</p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Nova data"><Input type="date" value={day} onChange={(e) => { setDay(e.target.value); setOutside(false); }} /></Field>
          <Field label="Horário"><Input type="time" step={300} value={start} onChange={(e) => { setStart(e.target.value); setOutside(false); }} /></Field>
          <Field label="Duração"><DurationSelect value={duration} onChange={setDuration} /></Field>
        </div>
        {a.series_id && <ScopeChoice value={scope} onChange={setScope} />}
        {outside && <Notice tone="warn">O novo horário está fora do período de atendimento do profissional.</Notice>}
      </div>
    </Modal>
  );
}
const shortDate = (iso: string) => dayMonth(iso);

function CancelModal({ a, onClose, onDone }: { a: Appt; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState(""), [by, setBy] = useState<"patient" | "clinic">("patient"), [scope, setScope] = useState<"one" | "following">("one");
  const save = useAction(() => api.post(`/appointments/${a.id}/cancel`, { reason: reason || null, by, scope }), {
    done: (r) => (r.paid_to_review ? "Sessão cancelada. Há pagamento recebido para revisar no financeiro." : r.canceled > 1 ? `${r.canceled} sessões canceladas.` : "Sessão cancelada."), onDone });
  return (
    <Modal title="Cancelar sessão" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button variant="danger" busy={save.isPending} onClick={() => save.mutate()}>Cancelar sessão</Button></>}>
      <div className="space-y-4">
        <p className="nums">{a.patient.name}, {shortDate(a.starts_at)} às {hm(a.starts_at)}. O horário fica livre e a cobrança em aberto é cancelada.</p>
        {a.series_id && <ScopeChoice value={scope} onChange={setScope} />}
        <Field label="Quem pediu"><Select value={by} onChange={(e) => setBy(e.target.value as "clinic")}><option value="patient">Paciente</option><option value="clinic">Consultório</option></Select></Field>
        <Field label="Motivo (opcional)" hint="Visível para a recepção."><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      </div>
    </Modal>
  );
}

function EditModal({ a, onClose }: { a: Appt; onClose: () => void }) {
  const [f, setF] = useState({ modality: a.modality, meeting_url: a.meeting_url ?? "", price_cents: a.price_cents, notes: a.notes ?? "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useAction(() => api.patch(`/appointments/${a.id}`, { ...f, meeting_url: f.meeting_url || null, notes: f.notes || null }), { done: "Sessão atualizada.", onDone: onClose, onError: (e) => setErrors(e.fields) });
  return (
    <Modal title="Editar sessão" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate()}>Salvar</Button></>}>
      <div className="space-y-4">
        <Field label="Modalidade"><Select value={f.modality} onChange={(e) => setF({ ...f, modality: e.target.value as "online" })}><option value="in_person">Presencial</option><option value="online">Online</option></Select></Field>
        {f.modality === "online" && <Field label="Link da sala" error={errors.meeting_url}><Input type="url" placeholder="https://" value={f.meeting_url} onChange={(e) => setF({ ...f, meeting_url: e.target.value })} /></Field>}
        <Field label="Valor"><MoneyInput value={f.price_cents} onChange={(price_cents) => setF({ ...f, price_cents })} /></Field>
        <Field label="Observação administrativa" hint="Não escreva informações clínicas aqui."><Textarea value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

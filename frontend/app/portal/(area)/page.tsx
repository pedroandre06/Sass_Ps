"use client";
import { useState } from "react";
import { Badge, Button, Card, Empty, Field, Input, Modal, Query, SessionBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { MODALITY, capital, date, hm, longDay, phone, ymd } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";

export default function Page() {
  const q = useApi("/portal/home", undefined, { poll: 120_000 }), [ask, setAsk] = useState<{ kind: "reschedule" | "cancel"; a: any } | null>(null);
  return <Query q={q}>{(d) => <div className="space-y-5">
    <section><h1 className="mb-3 text-xl">Próximas sessões</h1>
      {d.upcoming.length ? <ul className="space-y-3">{d.upcoming.map((a: any) => (
        <li key={a.id} className="rounded-xl border border-line bg-paper px-5 py-4">
          <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="font-display text-lg font-semibold">{capital(longDay(a.starts_at))}, às <span className="nums">{hm(a.starts_at)}</span></p><p className="text-soft">{MODALITY[a.modality]}, com {a.professional.name} (CRP {a.professional.crp})</p></div>{a.request_pending && <Badge tone="lilac">Pedido em análise</Badge>}</div>
          <div className="mt-3 flex flex-wrap gap-2">{a.meeting_url && <a href={a.meeting_url} target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center rounded-lg bg-brand px-4 font-medium text-white hover:bg-brand-dark">Entrar na sala</a>}{!a.request_pending && <><Button variant="secondary" onClick={() => setAsk({ kind: "reschedule", a })}>Pedir outro horário</Button><Button variant="ghost" onClick={() => setAsk({ kind: "cancel", a })}>Pedir cancelamento</Button></>}</div>
        </li>))}</ul> : <Card><Empty title="Nenhuma sessão marcada" text="Quando o consultório agendar, a sessão aparece aqui." /></Card>}
    </section>
    {d.past.length > 0 && <Card flush title="Sessões anteriores"><ul className="divide-y divide-line">{d.past.map((a: any) => <li key={a.id} className="nums flex items-center justify-between px-5 py-3"><span>{date(a.starts_at)}, {hm(a.starts_at)}</span><SessionBadge status={a.status} /></li>)}</ul></Card>}
    <p className="text-soft">{d.clinic.name}{d.clinic.phone && `, ${phone(d.clinic.phone)}`}{d.clinic.email && `, ${d.clinic.email}`}{d.clinic.address && <><br />{d.clinic.address}</>}</p>
    {ask && <Ask {...ask} onClose={() => setAsk(null)} />}
  </div>}</Query>;
}
function Ask({ kind, a, onClose }: { kind: "reschedule" | "cancel"; a: any; onClose: () => void }) {
  const [day, setDay] = useState(ymd(a.starts_at)), [start, setStart] = useState(hm(a.starts_at)), [message, setMessage] = useState("");
  const send = useAction(() => api.post(`/portal/appointments/${a.id}/requests`, { kind, message: message || null, ...(kind === "reschedule" && { day, start }) }), { done: "Pedido enviado ao consultório.", onDone: onClose });
  return (
    <Modal title={kind === "cancel" ? "Pedir cancelamento" : "Pedir outro horário"} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={send.isPending} onClick={() => send.mutate()}>Enviar pedido</Button></>}>
      <p className="nums mb-4">Sessão de {date(a.starts_at)} às {hm(a.starts_at)}. Ela continua marcada até o consultório responder.</p>
      {kind === "reschedule" && <div className="mb-4 grid gap-4 sm:grid-cols-2"><Field label="Data que prefere"><Input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></Field><Field label="Horário que prefere"><Input type="time" value={start} onChange={(e) => setStart(e.target.value)} /></Field></div>}
      <Field label="Recado (opcional)" hint="A recepção também lê este recado. Deixe assuntos pessoais para a sessão."><Textarea maxLength={500} value={message} onChange={(e) => setMessage(e.target.value)} /></Field>
    </Modal>
  );
}

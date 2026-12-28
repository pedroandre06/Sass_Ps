"use client";
import { CalendarPlus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { C, MonthChart } from "@/components/charts";
import { DayLine } from "@/components/day-line";
import { BookModal, SessionModal } from "@/components/session";
import { Button, Card, Empty, Figure, LinkButton, Notice, PageHead, Query } from "@/components/ui";
import { brl, brlShort, capital, hm, longDay, monthName, percent, shortDay } from "@/lib/format";
import { useApi, useMe, type Appt } from "@/lib/hooks";

export default function Page() {
  const { data: me } = useMe();
  const q = useApi("/dashboard", undefined, { poll: 60_000 });
  const [open, setOpen] = useState<string | null>(null), [booking, setBooking] = useState(false);
  return (
    <Query q={q} rows={8}>{(d) => {
      const m = d.month, f = d.finance, count = d.today_sessions.length;
      return <>
        <PageHead title={capital(longDay(d.today))} text={count ? `${count} ${count === 1 ? "sessão" : "sessões"} hoje` : "Nenhuma sessão marcada para hoje"}>
          <Button onClick={() => setBooking(true)}><CalendarPlus className="size-4.5" />Agendar sessão</Button>
        </PageHead>

        {d.patients.total === 0 && (
          <Notice className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <span>Seu consultório está pronto. Comece cadastrando o primeiro paciente.</span><LinkButton href="/pacientes?novo=1">Cadastrar paciente</LinkButton>
          </Notice>
        )}
        {count > 0 && <section aria-label="Linha do dia" className="mb-6 rounded-xl border border-line bg-paper px-5 py-3"><DayLine sessions={d.today_sessions} now={d.now} onOpen={setOpen} /></section>}
        {d.unmarked.length > 0 && <Unmarked items={d.unmarked} onOpen={setOpen} />}

        <div className="grid gap-5 lg:grid-cols-3">
          <Card title={`Sessões em ${monthName(d.today)}`}>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-5">
              <Figure label="Realizadas" value={m.completed} /><Figure label="Agendadas" value={m.scheduled} />
              <Figure label="Canceladas" value={m.canceled} note={m.no_show ? `e ${m.no_show} ${m.no_show === 1 ? "falta" : "faltas"}` : undefined} /><Figure label="Comparecimento" value={percent(m.attendance_rate)} />
            </dl>
          </Card>
          {f ? <Card title="Financeiro" action={<Link href="/financeiro" className="text-sm font-medium text-brand hover:underline">Abrir</Link>}>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-5">
              <Figure label="Recebido no mês" value={brlShort(f.month_cents)} /><Figure label="Recebido no ano" value={brlShort(f.year_cents)} />
              <Figure label="Pendente até hoje" value={brlShort(f.open.due_cents)} note={`${f.open.due_count} ${f.open.due_count === 1 ? "sessão" : "sessões"}`} /><Figure label="Em atraso" value={brlShort(f.open.overdue_cents)} tone={f.open.overdue_cents ? "bad" : undefined} />
            </dl>
          </Card> : null}
          <Card title="Pacientes" action={<Link href="/pacientes" className="text-sm font-medium text-brand hover:underline">Abrir</Link>}>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-5"><Figure label="Ativos" value={d.patients.active} /><Figure label="Cadastrados" value={d.patients.total} /><Figure label="Novos no mês" value={d.patients.new} /></dl>
          </Card>
          <Card title="Próximas sessões" flush className="lg:row-span-2">
            {d.upcoming.length ? <ul className="divide-y divide-line">{d.upcoming.map((a: Appt) => (
              <li key={a.id}><button type="button" onClick={() => setOpen(a.id)} className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-mist">
                <i className="h-9 w-1 shrink-0 rounded" style={{ background: `var(--prof-${a.professional.color % 6})` }} />
                <span className="min-w-0 flex-1"><b className="block truncate font-medium">{a.patient.name}</b><span className="nums text-sm text-soft">{capital(shortDay(a.starts_at))}, {hm(a.starts_at)}</span></span>
              </button></li>))}</ul> : <Empty title="Agenda livre" text="Não há sessões marcadas depois de hoje." />}
          </Card>
          {f && <>
            <Card title="Evolução do faturamento" className="lg:col-span-2"><MonthChart kind="line" label="Valor recebido por mês nos últimos 12 meses" rows={d.series} series={[{ key: "received_cents", name: "Recebido", color: C.a }]} format={brl} short={brlShort} /></Card>
            <Card title="Pagamentos recebidos e pendentes" className="lg:col-span-2"><MonthChart label="Pagamentos recebidos e pendentes por mês" rows={d.series} series={[{ key: "received_cents", name: "Recebidos", color: C.a }, { key: "pending_cents", name: "Pendentes", color: C.b }]} format={brl} short={brlShort} /></Card>
          </>}
          <Card title="Sessões por mês" className={f ? "lg:col-span-2" : ""}><MonthChart label="Sessões por mês" rows={d.series} series={[{ key: "completed", name: "Realizadas", color: C.a }, { key: "canceled", name: "Canceladas", color: C.b }, { key: "no_show", name: "Faltas", color: C.c }]} /></Card>
          <Card title="Pacientes novos por mês"><MonthChart label="Pacientes novos por mês" rows={d.series} series={[{ key: "new_patients", name: "Novos", color: C.d }]} /></Card>
        </div>
        {open && <SessionModal id={open} onClose={() => setOpen(null)} />}
        {booking && me && <BookModal onClose={() => setBooking(false)} />}
      </>;
    }}</Query>
  );
}

function Unmarked({ items, onOpen }: { items: Appt[]; onOpen: (id: string) => void }) {
  return (
    <details className="mb-6 rounded-xl border border-line bg-warn-pale text-warn">
      <summary className="px-5 py-3 font-medium">{items.length === 1 ? "1 sessão passada ainda não foi marcada" : `${items.length}${items.length === 20 ? " ou mais" : ""} sessões passadas ainda não foram marcadas`} como realizada ou falta</summary>
      <ul className="nums flex flex-wrap gap-2 px-5 pb-4">{items.map((a) => <li key={a.id}><button type="button" onClick={() => onOpen(a.id)} className="rounded-md bg-paper px-3 py-1.5 text-ink hover:bg-mist">{shortDay(a.starts_at)}, {hm(a.starts_at)}, {a.patient.name}</button></li>)}</ul>
    </details>
  );
}

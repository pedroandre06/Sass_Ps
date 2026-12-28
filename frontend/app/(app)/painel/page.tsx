"use client";
import { CalendarPlus, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { C, MonthChart } from "@/components/charts";
import { DayLine } from "@/components/day-line";
import { BookModal, SessionModal } from "@/components/session";
import { Button, Card, Empty, Figure, LinkButton, Notice, PageHead, Query, cx } from "@/components/ui";
import { MODALITY, brl, brlShort, capital, hm, longDay, monthName, percent, shortDay } from "@/lib/format";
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
          <Button className="!rounded-xl !px-5" onClick={() => setBooking(true)}><CalendarPlus className="size-4.5" />Agendar sessão</Button>
        </PageHead>

        {d.patients.total === 0 && (
          <Notice className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <span>Seu consultório está pronto. Comece cadastrando o primeiro paciente.</span><LinkButton href="/pacientes?novo=1">Cadastrar paciente</LinkButton>
          </Notice>
        )}
        {count > 0 && <section aria-label="Linha do dia" className={cx(PANEL, "mb-5 p-4 sm:p-5")}><h2 className="mb-2 text-xs font-semibold tracking-wider text-soft uppercase">Linha do tempo do dia</h2><DayLine sessions={d.today_sessions} now={d.now} onOpen={setOpen} /></section>}
        {d.unmarked.length > 0 && <Unmarked items={d.unmarked} onOpen={setOpen} />}

        <div className="grid gap-5 md:grid-cols-3">
          <Card className={PANEL} title={`Sessões em ${monthName(d.today)}`}>
            <p className="text-xs font-medium text-soft">Comparecimento</p>
            <p className="nums text-3xl font-bold tracking-tight text-brand">{percent(m.attendance_rate)}</p>
            <div aria-hidden className="mt-3 h-2 overflow-hidden rounded-full bg-mist"><div className="h-full rounded-full bg-brand" style={{ width: `${m.attendance_rate ?? 0}%` }} /></div>
            <Stats><Figure label="Realizadas" value={m.completed} /><Figure label="Agendadas" value={m.scheduled} /><Figure label="Canceladas" value={m.canceled} note={m.no_show ? `e ${m.no_show} ${m.no_show === 1 ? "falta" : "faltas"}` : undefined} /></Stats>
          </Card>
          {f ? <Card className={PANEL} title="Financeiro" action={<Link href="/financeiro" className={MORE}>Abrir →</Link>}>
            <p className="text-xs font-medium text-soft">Recebido no mês</p>
            <p className="sensitive nums text-3xl font-bold tracking-tight text-good">{brlShort(f.month_cents)}</p>
            <Stats>
              <Figure label="No ano" value={<span className="sensitive">{brlShort(f.year_cents)}</span>} />
              <Figure label="Pendente" value={<span className="sensitive">{brlShort(f.open.due_cents)}</span>} note={`${f.open.due_count} ${f.open.due_count === 1 ? "sessão" : "sessões"}`} />
              <Figure label="Em atraso" value={<span className="sensitive">{brlShort(f.open.overdue_cents)}</span>} tone={f.open.overdue_cents ? "bad" : undefined} />
            </Stats>
          </Card> : null}
          <Card className={PANEL} title="Pacientes" action={<Link href="/pacientes" className={MORE}>Abrir →</Link>}>
            <p className="text-xs font-medium text-soft">Ativos</p>
            <p className="nums text-3xl font-bold tracking-tight">{d.patients.active}</p>
            <Stats><Figure label="Cadastrados" value={d.patients.total} /><Figure label="Novos no mês" value={d.patients.new} /></Stats>
          </Card>
        </div>

        <div className="mt-5 grid gap-5 lg:grid-cols-12">
          <Card className={cx(PANEL, f ? "lg:col-span-5" : "lg:col-span-12")} title="Próximas sessões" action={<Link href="/agenda" className={MORE}>Ver agenda</Link>}>
            {d.upcoming.length ? <ul className="space-y-3">{d.upcoming.map((a: Appt) => (
              <li key={a.id}><button type="button" onClick={() => setOpen(a.id)} className="flex w-full items-center gap-3 rounded-xl border border-line bg-mist p-3.5 text-left hover:bg-brand-pale">
                <i className="h-10 w-1 shrink-0 rounded-full" style={{ background: `var(--prof-${a.professional.color % 6})` }} />
                <span className="min-w-0 flex-1"><b className="sensitive block truncate text-sm font-semibold">{a.patient.name}</b><span className="nums text-xs text-soft">{capital(shortDay(a.starts_at))} · {hm(a.starts_at)} · {MODALITY[a.modality]}</span></span>
              </button></li>))}</ul> : <Empty title="Agenda livre" text="Não há sessões marcadas depois de hoje." />}
          </Card>
          {f && <Card className={cx(PANEL, "lg:col-span-7")} title="Evolução do faturamento"><div className="sensitive"><MonthChart label="Valor recebido por mês nos últimos 6 meses" rows={d.series.slice(-6)} series={[{ key: "received_cents", name: "Recebido", color: "var(--color-brand)" }]} format={brl} short={brlShort} /></div></Card>}
        </div>

        <div className="mt-5 grid gap-5 lg:grid-cols-2">
          {f && <Card className={cx(PANEL, "lg:col-span-2")} title="Pagamentos recebidos e pendentes"><div className="sensitive"><MonthChart label="Pagamentos recebidos e pendentes por mês" rows={d.series} series={[{ key: "received_cents", name: "Recebidos", color: C.a }, { key: "pending_cents", name: "Pendentes", color: C.b }]} format={brl} short={brlShort} /></div></Card>}
          <Card className={PANEL} title="Sessões por mês"><MonthChart label="Sessões por mês" rows={d.series} series={[{ key: "completed", name: "Realizadas", color: C.a }, { key: "canceled", name: "Canceladas", color: C.b }, { key: "no_show", name: "Faltas", color: C.c }]} /></Card>
          <Card className={PANEL} title="Pacientes novos por mês"><MonthChart label="Pacientes novos por mês" rows={d.series} series={[{ key: "new_patients", name: "Novos", color: C.d }]} /></Card>
        </div>
        {open && <SessionModal id={open} onClose={() => setOpen(null)} />}
        {booking && me && <BookModal onClose={() => setBooking(false)} />}
      </>;
    }}</Query>
  );
}

const PANEL = "!rounded-2xl shadow-[0_1px_3px_rgb(15_23_42/0.04)]";
const MORE = "text-xs font-semibold text-brand hover:underline";
const Stats = ({ children }: { children: React.ReactNode }) => <dl className="mt-5 grid grid-cols-3 gap-2 border-t border-line pt-4">{children}</dl>;

function Unmarked({ items, onOpen }: { items: Appt[]; onOpen: (id: string) => void }) {
  return (
    <div className="mb-5 rounded-2xl border border-warn/25 bg-warn-pale px-5 py-3.5 text-warn">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex items-center gap-3 text-sm font-medium"><TriangleAlert className="size-4.5 shrink-0" aria-hidden />{items.length === 1 ? "1 sessão passada ainda não foi marcada" : `${items.length}${items.length === 20 ? " ou mais" : ""} sessões passadas ainda não foram marcadas`} como realizada ou falta</p>
        <button type="button" onClick={() => onOpen(items[0].id)} className="rounded-xl bg-warn px-4 py-2 text-xs font-semibold text-white hover:opacity-90">Revisar agora</button>
      </div>
      {items.length > 1 && <details className="mt-2"><summary className="text-sm">Ver todas</summary><ul className="nums mt-2 flex flex-wrap gap-2">{items.map((a) => <li key={a.id}><button type="button" onClick={() => onOpen(a.id)} className="rounded-lg bg-paper px-3 py-1.5 text-ink hover:bg-mist">{shortDay(a.starts_at)}, {hm(a.starts_at)}, <span className="sensitive">{a.patient.name}</span></button></li>)}</ul></details>}
    </div>
  );
}

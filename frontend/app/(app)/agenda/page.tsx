"use client";
import { CalendarPlus, ChevronLeft, ChevronRight, Video } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { BookModal, SessionModal } from "@/components/session";
import { Button, Field, Input, Loading, Modal, Notice, Segmented, Select, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { WEEKDAYS, addDays, addMonths, capital, date, hm, longDay, minutes, monday, monthEnd, monthName, shortDay, toHm, ymd } from "@/lib/format";
import { useAction, useApi, useMe, useProfessionals, type Appt, type Me } from "@/lib/hooks";

type View = "day" | "week" | "month";
const HOUR = 60; // altura de uma hora em px

export default function Page() {
  const { data: me } = useMe();
  return me ? <Suspense><Agenda me={me} /></Suspense> : <Loading />;
}

function Agenda({ me }: { me: Me }) {
  const params = useSearchParams();
  const today = me.clinic.today;
  const [view, setView] = useState<View>("week"), [day, setDay] = useState(today), [prof, setProf] = useState("");
  const [booking, setBooking] = useState<{ day?: string; start?: string } | null>(null);
  const [open, setOpen] = useState<{ id: string; move?: { day: string; start: string } } | null>(null);
  useEffect(() => { if (window.innerWidth < 760) setView("day"); }, []);

  const first = view === "day" ? day : view === "week" ? monday(day) : monday(addMonths(day, 0));
  const last = view === "day" ? day : view === "week" ? addDays(first, 6) : addDays(monday(monthEnd(day)), 6);
  const days = Array.from({ length: Math.round((Date.parse(last) - Date.parse(first)) / 86_400_000) + 1 }, (_, i) => addDays(first, i));
  const q = useApi<Appt[]>("/appointments", { start: first, end: last, professional_id: prof }, { poll: 60_000 });
  const { data: profs } = useProfessionals();
  const items = q.data?.filter((a) => a.status !== "canceled") ?? [];
  const step = (n: number) => setDay(view === "day" ? addDays(day, n) : view === "week" ? addDays(day, 7 * n) : addMonths(day, n));
  const title = view === "day" ? capital(longDay(day)) : view === "month" ? capital(monthName(day)) : first.slice(0, 7) === last.slice(0, 7) ? capital(monthName(first)) : `${capital(monthName(first)).split(" de ")[0]} e ${monthName(last)}`;
  const color = profs?.find((p) => p.id === prof);
  const hours = (color ?? (me.role === "psychologist" ? profs?.find((p) => p.id === me.professional_id) : undefined))?.working_hours;

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-3">
        <h1 className="mr-auto text-[1.65rem]">{title}</h1>
        <span className="flex items-center">
          <button type="button" aria-label="Anterior" onClick={() => step(-1)} className="grid size-10 place-items-center rounded-lg hover:bg-paper"><ChevronLeft className="size-5" /></button>
          <Button variant="secondary" onClick={() => setDay(today)}>Hoje</Button>
          <button type="button" aria-label="Próximo" onClick={() => step(1)} className="grid size-10 place-items-center rounded-lg hover:bg-paper"><ChevronRight className="size-5" /></button>
        </span>
        <Segmented label="Visualização" value={view} onChange={setView} options={[["day", "Dia"], ["week", "Semana"], ["month", "Mês"]]} />
        {me.role !== "psychologist" && (profs?.length ?? 0) > 1 && <Select aria-label="Profissional" className="!w-auto max-w-44 text-ellipsis" value={prof} onChange={(e) => setProf(e.target.value)}><option value="">Todos os profissionais</option>{profs!.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>}
        <Button onClick={() => setBooking({ day: day < today ? today : day })}><CalendarPlus className="size-4.5" />Agendar</Button>
      </div>
      <Requests highlight={params.has("pedidos")} />
      {q.error && <Notice tone="bad" className="mb-4">{q.error.message}</Notice>}
      <div aria-busy={q.isFetching && !q.data}>
        {view === "month"
          ? <MonthGrid days={days} month={day.slice(0, 7)} today={today} items={items} onDay={(d) => { setDay(d); setView("day"); }} onOpen={(id) => setOpen({ id })} />
          : <TimeGrid days={days} today={today} items={items} hours={hours} onSlot={(d, start) => setBooking({ day: d, start })} onOpen={(id) => setOpen({ id })} onMove={(id, d, start) => setOpen({ id, move: { day: d, start } })} />}
      </div>
      {(profs?.length ?? 0) > 1 && !prof && me.role !== "psychologist" && <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-soft">{profs!.filter((p) => p.active).map((p) => <li key={p.id} className="flex items-center gap-1.5"><i className="size-2.5 rounded-[3px]" style={{ background: `var(--prof-${p.color % 6})` }} />{p.name}</li>)}</ul>}
      {booking && <BookModal {...booking} professionalId={prof || undefined} onClose={() => setBooking(null)} />}
      {open && <SessionModal {...open} onClose={() => setOpen(null)} />}
    </>
  );
}

/** Divide a largura entre sessões simultâneas de profissionais diferentes. */
function lanes(list: Appt[]) {
  const out: { a: Appt; start: number; lane: number; of: number }[] = [];
  let group: typeof out = [], end = -1;
  const close = () => { const of = Math.max(...group.map((g) => g.lane)) + 1; group.forEach((g) => (g.of = of)); out.push(...group); group = []; };
  for (const a of [...list].sort((x, y) => x.starts_at.localeCompare(y.starts_at))) {
    const start = minutes(a.starts_at);
    if (group.length && start >= end) close();
    if (!group.length) end = -1;
    let lane = 0;
    while (group.some((g) => g.lane === lane && g.start + g.a.duration > start)) lane++;
    group.push({ a, start, lane, of: 1 });
    end = Math.max(end, start + a.duration);
  }
  if (group.length) close();
  return out;
}

function TimeGrid({ days, today, items, hours, onSlot, onOpen, onMove }: { days: string[]; today: string; items: Appt[]; hours?: Record<string, [string, string][]>; onSlot: (d: string, start: string) => void; onOpen: (id: string) => void; onMove: (id: string, d: string, start: string) => void }) {
  const box = useRef<HTMLDivElement>(null), drag = useRef(0);
  const [drop, setDrop] = useState<{ day: string; at: number } | null>(null);
  useEffect(() => { box.current?.scrollTo({ top: 7.5 * HOUR }); }, []);
  const at = (e: React.MouseEvent, offset = 0) => {
    const y = e.clientY - e.currentTarget.getBoundingClientRect().top - offset;
    return Math.max(0, Math.min(Math.round((y / HOUR) * 60 / 10) * 10, 23 * 60));
  };
  const cols = { gridTemplateColumns: `3.25rem repeat(${days.length}, minmax(${days.length > 1 ? "7rem" : "0"}, 1fr))` };
  return (
    <div ref={box} className="h-[calc(100dvh-13.5rem)] min-h-96 overflow-auto rounded-xl border border-line bg-paper">
      <div className="sticky top-0 z-10 grid border-b border-line bg-paper" style={cols}>
        <span className="sticky left-0 bg-paper" />
        {days.map((d) => (
          <div key={d} className="px-2 py-2 text-center text-sm">
            <span className={d === today ? "font-semibold text-brand" : "text-soft"}>{capital(shortDay(d).split(",")[0].replace(".", ""))}</span>{" "}
            <span className={cx("nums inline-grid size-7 place-items-center rounded-full font-semibold", d === today && "bg-brand text-white")}>{Number(d.slice(8))}</span>
          </div>
        ))}
      </div>
      <div className="relative grid" style={{ ...cols, height: 24 * HOUR }}>
        <div className="sticky left-0 z-[5] bg-paper">{Array.from({ length: 23 }, (_, h) => <span key={h} className="nums absolute right-2 -translate-y-1/2 text-xs text-soft" style={{ top: (h + 1) * HOUR }}>{String(h + 1).padStart(2, "0")}:00</span>)}</div>
        {days.map((d) => {
          const open = hours?.[String((new Date(`${d}T12:00:00Z`).getUTCDay() + 6) % 7)];
          return (
            <div key={d} className="relative cursor-pointer border-l border-line" onClick={(e) => { if (e.target === e.currentTarget) onSlot(d, toHm(Math.floor(at(e) / 30) * 30)); }}
              onDragOver={(e) => { e.preventDefault(); const t = at(e, drag.current); if (drop?.day !== d || drop.at !== t) setDrop({ day: d, at: t }); }}
              onDrop={(e) => { e.preventDefault(); setDrop(null); const id = e.dataTransfer.getData("text/plain"); if (id) onMove(id, d, toHm(at(e, drag.current))); }}
              style={{ backgroundImage: "linear-gradient(var(--color-line) 1px, transparent 1px)", backgroundSize: `100% ${HOUR}px`, backgroundColor: hours ? "var(--color-mist)" : undefined }}>
              {open?.map(([a, b]) => <i key={a} aria-hidden className="pointer-events-none absolute inset-x-0 bg-paper" style={{ top: (minutesOf(a) / 60) * HOUR, height: ((minutesOf(b) - minutesOf(a)) / 60) * HOUR, backgroundImage: "linear-gradient(var(--color-line) 1px, transparent 1px)", backgroundSize: `100% ${HOUR}px`, backgroundPositionY: -(minutesOf(a) % 60) }} />)}
              {drop?.day === d && <i aria-hidden className="pointer-events-none absolute inset-x-1 z-[3] h-0.5 bg-brand" style={{ top: (drop.at / 60) * HOUR }}><span className="nums absolute -top-6 left-0 rounded bg-brand px-1.5 text-xs text-white not-italic">{toHm(drop.at)}</span></i>}
              {lanes(items.filter((a) => ymd(a.starts_at) === d)).map(({ a, start, lane, of }) => (
                <button key={a.id} type="button" draggable={a.status === "scheduled"} onClick={() => onOpen(a.id)}
                  onDragStart={(e) => { drag.current = e.clientY - e.currentTarget.getBoundingClientRect().top; e.dataTransfer.setData("text/plain", a.id); e.dataTransfer.effectAllowed = "move"; }} onDragEnd={() => setDrop(null)}
                  className={cx("absolute z-[2] overflow-hidden rounded-md border-l-[3px] px-1.5 py-1 text-left text-sm leading-tight hover:z-[4] hover:brightness-95", a.status !== "scheduled" && "opacity-65")}
                  style={{ top: (start / 60) * HOUR + 1, height: Math.max((a.duration / 60) * HOUR - 2, 20), left: `calc(${(lane / of) * 100}% + 2px)`, width: `calc(${100 / of}% - 5px)`, borderColor: `var(--prof-${a.professional.color % 6})`, background: `color-mix(in srgb, var(--prof-${a.professional.color % 6}) 15%, white)` }}>
                  <b className={cx("block truncate font-medium", a.status === "no_show" && "line-through")}>{a.patient.name}</b>
                  <span className="nums flex items-center gap-1 text-xs"><span>{hm(a.starts_at)}</span>{a.modality === "online" && <Video className="size-3.5" aria-label="online" />}{a.status === "completed" && <span>realizada</span>}{a.status === "no_show" && <span>falta</span>}</span>
                </button>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}
const minutesOf = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));

function MonthGrid({ days, month, today, items, onDay, onOpen }: { days: string[]; month: string; today: string; items: Appt[]; onDay: (d: string) => void; onOpen: (id: string) => void }) {
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-paper">
      <div className="grid grid-cols-7 border-b border-line text-center text-sm text-soft">{WEEKDAYS.map((w) => <span key={w} className="py-2"><span className="sm:hidden">{w[0]}</span><span className="hidden sm:inline">{w}</span></span>)}</div>
      <div className="grid grid-cols-7">
        {days.map((d, i) => {
          const list = items.filter((a) => ymd(a.starts_at) === d);
          return (
            <div key={d} className={cx("min-h-20 min-w-0 border-line p-1 sm:min-h-28", i % 7 > 0 && "border-l", i > 6 && "border-t", d.slice(0, 7) !== month && "bg-mist text-soft")}>
              <button type="button" onClick={() => onDay(d)} aria-label={`Abrir ${longDay(d)}, ${list.length} sessões`} className={cx("nums grid size-7 place-items-center rounded-full text-sm font-medium hover:bg-brand-pale", d === today && "bg-brand text-white hover:bg-brand-dark")}>{Number(d.slice(8))}</button>
              <div className="mt-0.5 hidden space-y-0.5 sm:block">
                {list.slice(0, 3).map((a) => <button key={a.id} type="button" onClick={() => onOpen(a.id)} className="nums block w-full truncate rounded px-1.5 py-0.5 text-left text-xs text-ink hover:brightness-95" style={{ background: `color-mix(in srgb, var(--prof-${a.professional.color % 6}) 16%, white)` }}>{hm(a.starts_at)} {a.patient.name.split(" ")[0]}</button>)}
                {list.length > 3 && <button type="button" onClick={() => onDay(d)} className="px-1.5 text-xs font-medium text-brand">mais {list.length - 3}</button>}
              </div>
              {list.length > 0 && <span className="nums mt-1 block text-center text-xs font-medium text-brand sm:hidden">{list.length}</span>}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Requests({ highlight }: { highlight: boolean }) {
  const q = useApi<any[]>("/change-requests", undefined, { poll: 60_000 });
  const [move, setMove] = useState<any>(null);
  const resolve = useAction((v: { id: string; body: object }) => api.post(`/change-requests/${v.id}/resolve`, v.body), { done: "Pedido respondido." });
  if (!q.data?.length) return highlight && q.data ? <Notice className="mb-4">Não há pedidos aguardando resposta.</Notice> : null;
  return (
    <section className="mb-4 rounded-xl border border-line bg-lilac-pale px-5 py-3">
      <h2 className="text-base">Pedidos de pacientes</h2>
      <ul className="divide-y divide-lilac/15">
        {q.data.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="nums min-w-0"><b className="font-medium">{r.appointment.patient.name}</b> quer {r.kind === "cancel" ? "cancelar" : "reagendar"} a sessão de {shortDay(r.appointment.starts_at)}, {hm(r.appointment.starts_at)}.
              {r.preferred_at && <> Sugeriu {shortDay(r.preferred_at)}, {hm(r.preferred_at)}.</>}{r.message && <p className="text-soft">“{r.message}”</p>}</div>
            <span className="flex gap-2"><Button variant="secondary" disabled={resolve.isPending} onClick={() => resolve.mutate({ id: r.id, body: { approve: false } })}>Recusar</Button>
              <Button disabled={resolve.isPending} onClick={() => (r.kind === "cancel" ? resolve.mutate({ id: r.id, body: { approve: true } }) : setMove(r))}>{r.kind === "cancel" ? "Cancelar sessão" : "Escolher horário"}</Button></span>
          </li>
        ))}
      </ul>
      {move && <Accept r={move} onClose={() => setMove(null)} />}
    </section>
  );
}
function Accept({ r, onClose }: { r: any; onClose: () => void }) {
  const from = r.preferred_at ?? r.appointment.starts_at;
  const [day, setDay] = useState(ymd(from)), [start, setStart] = useState(hm(from)), [outside, setOutside] = useState(false);
  const save = useAction(() => api.post(`/change-requests/${r.id}/resolve`, { approve: true, day, start, force_hours: outside }), { done: "Sessão reagendada.", onDone: onClose, onError: (e) => { if (e.code === "outside_hours") { setOutside(true); return true; } } });
  return (
    <Modal title={`Reagendar ${r.appointment.patient.name}`} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate()}>{outside ? "Reagendar mesmo assim" : "Reagendar"}</Button></>}>
      <p className="nums mb-4 text-soft">Marcada hoje para {date(r.appointment.starts_at)} às {hm(r.appointment.starts_at)}.</p>
      <div className="grid gap-4 sm:grid-cols-2"><Field label="Nova data"><Input type="date" value={day} onChange={(e) => { setDay(e.target.value); setOutside(false); }} /></Field><Field label="Horário"><Input type="time" value={start} onChange={(e) => { setStart(e.target.value); setOutside(false); }} /></Field></div>
      {outside && <Notice tone="warn" className="mt-4">O horário está fora do período de atendimento do profissional.</Notice>}
    </Modal>
  );
}

"use client";
import { hm, minutes, toHm } from "@/lib/format";
import type { Appt } from "@/lib/hooks";
import { cx } from "./ui";

/** Linha do dia: sessões e intervalos em escala, com a hora atual marcada. */
export function DayLine({ sessions, now, onOpen }: { sessions: Pick<Appt, "id" | "starts_at" | "duration" | "modality" | "status" | "patient" | "professional">[]; now?: string; onOpen?: (id: string) => void }) {
  const starts = sessions.map((s) => minutes(s.starts_at));
  const from = Math.floor(Math.min(8 * 60, ...starts) / 60) * 60;
  const to = Math.ceil(Math.max(18 * 60, ...sessions.map((s, i) => starts[i] + s.duration)) / 60) * 60;
  const span = to - from, pos = (m: number) => `${((m - from) / span) * 100}%`;
  const current = now ? minutes(now) : null;
  // Profissionais diferentes ao mesmo tempo ocupam faixas separadas.
  const lanes: number[] = [];
  const placed = sessions.map((s, i) => {
    let lane = lanes.findIndex((end) => end <= starts[i]);
    if (lane < 0) lane = lanes.push(0) - 1;
    lanes[lane] = starts[i] + s.duration;
    return { ...s, start: starts[i], lane };
  });
  const hours = Array.from({ length: span / 60 + 1 }, (_, i) => from + i * 60);
  return (
    <div>
      <div className="relative hidden pt-6 pb-1 sm:block" style={{ height: 34 + Math.max(lanes.length, 1) * 60 }}>
        {hours.map((h, i) => (
          <div key={h} className="absolute inset-y-0 border-l border-line" style={{ left: pos(h) }}>
            {i < hours.length - 1 && <span className="nums absolute top-0 left-1.5 text-xs text-soft">{toHm(h).slice(0, 2)}h</span>}
          </div>
        ))}
        {placed.map((s) => (
          <button key={s.id} type="button" onClick={() => onOpen?.(s.id)} disabled={!onOpen}
            aria-label={`${hm(s.starts_at)}, ${s.patient.name}`} title={`${hm(s.starts_at)} ${s.patient.name}`}
            className={cx("absolute h-[54px] overflow-hidden rounded-md border-l-4 px-2 py-1.5 text-left leading-tight enabled:hover:brightness-95", s.status === "completed" && "opacity-65", s.status === "no_show" && "opacity-65 [&_b]:line-through")}
            style={{ left: `calc(${pos(s.start)} + 1px)`, width: `calc(${(s.duration / span) * 100}% - 2px)`, top: 26 + s.lane * 60, borderColor: `var(--prof-${s.professional.color % 6})`, background: `color-mix(in srgb, var(--prof-${s.professional.color % 6}) 14%, white)` }}>
            <span className="nums block text-xs">{hm(s.starts_at)}</span>
            <b className="sensitive block truncate text-sm font-medium">{s.patient.name.split(" ")[0]}</b>
          </button>
        ))}
        {current !== null && current >= from && current <= to && (
          <div aria-hidden className="absolute top-4 bottom-0 w-0.5 bg-ink" style={{ left: pos(current) }}><i className="absolute -top-1 -left-[3px] size-2 rounded-full bg-ink" /></div>
        )}
      </div>
      <ol className="divide-y divide-line sm:hidden">
        {placed.map((s) => (
          <li key={s.id}><button type="button" onClick={() => onOpen?.(s.id)} className="flex min-h-12 w-full items-center gap-3 py-2 text-left">
            <span className="nums w-12 font-medium">{hm(s.starts_at)}</span><i className="h-8 w-1 rounded" style={{ background: `var(--prof-${s.professional.color % 6})` }} />
            <span className="sensitive min-w-0 truncate">{s.patient.name}</span>
          </button></li>
        ))}
      </ol>
    </div>
  );
}

"use client";
import { useEffect, useRef, useState } from "react";
import { capital, monthName, monthShort } from "@/lib/format";

export type Series = { key: string; name: string; color: string };
type Row = { month: string } & Record<string, any>;

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    watch.observe(ref.current!);
    return () => watch.disconnect();
  }, []);
  return [ref, width] as const;
}

function ticks(max: number): number[] {
  if (max <= 0) return [0, 1];
  const raw = max / 3, power = 10 ** Math.floor(Math.log10(raw));
  const step = Math.max([1, 2, 2.5, 5, 10].find((m) => m * power >= raw)! * power, 1);
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

/** Colunas empilhadas ou linha, uma posição por mês, com dica ao passar o cursor e tabela equivalente. */
export function MonthChart({ rows, series, kind = "bar", format = String, short = format, label }: {
  rows: Row[]; series: Series[]; kind?: "bar" | "line"; format?: (v: number) => string; short?: (v: number) => string; label: string;
}) {
  const [ref, width] = useWidth();
  const [active, setActive] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const total = (r: Row) => series.reduce((s, x) => s + (r[x.key] ?? 0), 0);
  const scale = ticks(Math.max(0, ...rows.map(total)));
  const top = scale.at(-1)!, H = 200, padT = 12, padB = 26;
  const padL = Math.max(...scale.map((t) => short(t).length)) * 7.2 + 10;
  const slot = Math.max((width - padL) / rows.length, 1), bar = Math.min(slot * 0.56, 24);
  const x = (i: number) => padL + slot * (i + 0.5), y = (v: number) => padT + (H - padT - padB) * (1 - v / top);
  const every = Math.ceil(38 / slot);
  const empty = rows.every((r) => total(r) === 0);

  return (
    <figure className="m-0">
      <div className="mb-2 flex min-h-6 flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm text-soft">
        <span className="flex flex-wrap gap-x-4 gap-y-1">
          {series.length > 1 && series.map((s) => <span key={s.key} className="flex items-center gap-1.5"><i className="size-2.5 rounded-[3px]" style={{ background: s.color }} />{s.name}</span>)}
        </span>
        <button type="button" onClick={() => setTable(!table)} className="text-brand hover:underline">{table ? "Ver gráfico" : "Ver tabela"}</button>
      </div>
      <div ref={ref} className="relative" onPointerLeave={() => setActive(null)}>
        {table ? (
          <div className="max-h-52 overflow-auto">
            <table className="nums w-full text-sm">
              <thead><tr className="text-left text-soft"><th className="py-1 font-medium">Mês</th>{series.map((s) => <th key={s.key} className="py-1 pl-3 text-right font-medium">{s.name}</th>)}</tr></thead>
              <tbody>{rows.map((r) => <tr key={r.month} className="border-t border-line"><td className="py-1">{monthShort(r.month)} {r.month.slice(0, 4)}</td>{series.map((s) => <td key={s.key} className="py-1 pl-3 text-right">{format(r[s.key] ?? 0)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        ) : empty ? (
          <p className="grid place-items-center text-soft" style={{ height: H }}>Sem dados neste período ainda.</p>
        ) : (
          <svg width="100%" height={H} role="img" aria-label={label} className="nums block">
            {width > 0 && <>
              {scale.map((t) => <g key={t}><line x1={padL} x2={width} y1={y(t)} y2={y(t)} stroke="var(--color-line)" /><text x={padL - 8} y={y(t) + 4} textAnchor="end" fontSize="12" fill="var(--color-soft)">{short(t)}</text></g>)}
              {rows.map((r, i) => i % every === (rows.length - 1) % every && <text key={r.month} x={x(i)} y={H - 6} textAnchor="middle" fontSize="12" fill="var(--color-soft)">{monthShort(r.month)}</text>)}
              {active !== null && <rect x={padL + slot * active} y={padT} width={slot} height={H - padT - padB} fill="var(--color-brand)" opacity="0.06" />}
              {kind === "line" ? series.map((s) => (
                <g key={s.key}>
                  <polyline points={rows.map((r, i) => `${x(i)},${y(r[s.key] ?? 0)}`).join(" ")} fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" />
                  {active !== null && <circle cx={x(active)} cy={y(rows[active][s.key] ?? 0)} r="4.5" fill={s.color} stroke="white" strokeWidth="2" />}
                  {active === null && <circle cx={x(rows.length - 1)} cy={y(rows.at(-1)![s.key] ?? 0)} r="4" fill={s.color} stroke="white" strokeWidth="2" />}
                </g>
              )) : rows.map((r, i) => {
                let base = 0;
                const last = series.findLast((s) => r[s.key] > 0)?.key;
                return <g key={r.month}>{series.map((s) => {
                  const v = r[s.key] ?? 0;
                  if (!v) return null;
                  const bottom = y(base) - (base ? 2 : 0), head = Math.min(y(base + v), bottom - 1), h = bottom - head;
                  base += v;
                  const rad = s.key === last ? Math.min(4, h, bar / 2) : 0, l = x(i) - bar / 2;
                  return <path key={s.key} fill={s.color} d={`M${l},${bottom}V${head + rad}q0,${-rad} ${rad},${-rad}h${bar - 2 * rad}q${rad},0 ${rad},${rad}V${bottom}Z`} />;
                })}</g>;
              })}
              {rows.map((r, i) => <rect key={r.month} x={padL + slot * i} y={0} width={slot} height={H} fill="transparent" onPointerEnter={() => setActive(i)} onPointerDown={() => setActive(i)} />)}
            </>}
          </svg>
        )}
        {active !== null && !table && !empty && (
          <div className="pointer-events-none absolute top-2 z-10 rounded-lg border border-line bg-paper px-3 py-2 text-sm shadow-lg" style={x(active) > width / 2 ? { right: width - x(active) + slot / 2 + 4 } : { left: x(active) + slot / 2 + 4 }}>
            <p className="font-medium whitespace-nowrap">{capital(monthName(`${rows[active].month}-01`))}</p>
            {series.map((s) => <p key={s.key} className="nums flex items-center justify-between gap-4 whitespace-nowrap"><span className="flex items-center gap-1.5 text-soft"><i className="size-2 rounded-[2px]" style={{ background: s.color }} />{s.name}</span>{format(rows[active][s.key] ?? 0)}</p>)}
          </div>
        )}
      </div>
    </figure>
  );
}
export const C = { a: "var(--prof-0)", b: "var(--prof-1)", c: "var(--prof-2)", d: "var(--prof-3)" };

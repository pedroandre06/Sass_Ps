"use client";
import { Eye, EyeOff, LoaderCircle, X } from "lucide-react";
import Link from "next/link";
import { cloneElement, useEffect, useId, useRef, useState } from "react";
import { PAYMENT, STATUS, WEEKDAYS, cpf as fmtCpf, phone as fmtPhone } from "@/lib/format";
import type { Hours } from "@/lib/hooks";

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

const VARIANTS = {
  primary: "bg-brand text-white hover:bg-brand-dark",
  secondary: "border border-line bg-paper text-ink hover:border-soft/50 hover:bg-mist",
  ghost: "text-brand hover:bg-brand-pale",
  danger: "bg-bad text-white hover:bg-bad/90",
};
const SHAPE = "inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 font-medium whitespace-nowrap transition-colors disabled:opacity-55";
type Variant = keyof typeof VARIANTS;

export function Button({ variant = "primary", busy, className, children, ...rest }: React.ComponentProps<"button"> & { variant?: Variant; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={rest.disabled || busy} className={cx(SHAPE, VARIANTS[variant], className)}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
export function LinkButton({ variant = "primary", className, ...rest }: React.ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link {...rest} className={cx(SHAPE, VARIANTS[variant], className)} />;
}

const CONTROL = "w-full min-h-10 rounded-lg border border-line bg-paper px-3 py-2 text-ink placeholder:text-soft/70 focus:border-brand focus:outline-2 focus:outline-brand/25 disabled:bg-mist disabled:text-soft aria-invalid:border-bad";
export const Input = ({ className, ...p }: React.ComponentProps<"input">) => <input {...p} className={cx(CONTROL, className)} />;
export const Textarea = ({ className, ...p }: React.ComponentProps<"textarea">) => <textarea rows={3} {...p} className={cx(CONTROL, className)} />;
export const Select = ({ className, ...p }: React.ComponentProps<"select">) => <select {...p} className={cx(CONTROL, "pr-8", className)} />;

export function PasswordInput(props: React.ComponentProps<"input">) {
  const [show, setShow] = useState(false);
  return (
    <span className="relative block">
      <Input {...props} type={show ? "text" : "password"} className="pr-11" />
      <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Ocultar senha" : "Mostrar senha"} className="absolute inset-y-0 right-0 grid w-10 place-items-center text-soft">
        {show ? <EyeOff className="size-4.5" /> : <Eye className="size-4.5" />}
      </button>
    </span>
  );
}

export function MoneyInput({ value, onChange, ...rest }: Omit<React.ComponentProps<"input">, "value" | "onChange"> & { value: number; onChange: (cents: number) => void }) {
  return (
    <span className="relative block">
      <span className="pointer-events-none absolute inset-y-0 left-3 grid place-items-center text-soft">R$</span>
      <Input {...rest} inputMode="numeric" className="nums pl-10" value={(value / 100).toLocaleString("pt-BR", { minimumFractionDigits: 2 })}
        onChange={(e) => onChange(Math.min(Number(e.target.value.replace(/\D/g, "")), 10_000_000))} />
    </span>
  );
}
export const PhoneInput = ({ value, onChange, ...rest }: Omit<React.ComponentProps<"input">, "value" | "onChange"> & { value: string; onChange: (v: string) => void }) => (
  <Input {...rest} type="tel" placeholder="(21) 99999-9999" value={fmtPhone(value)} onChange={(e) => onChange(e.target.value)} />
);
export const CpfInput = ({ value, onChange, ...rest }: Omit<React.ComponentProps<"input">, "value" | "onChange"> & { value: string; onChange: (v: string) => void }) => (
  <Input {...rest} inputMode="numeric" placeholder="000.000.000-00" value={fmtCpf(value)} onChange={(e) => onChange(e.target.value)} />
);

export function Field({ label, hint, error, className, children }: { label: string; hint?: React.ReactNode; error?: string; className?: string; children: React.ReactElement<any> }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">{label}</label>
      {cloneElement(children, { id, "aria-invalid": error ? true : undefined, "aria-describedby": error || hint ? `${id}-d` : undefined })}
      {(error || hint) && <p id={`${id}-d`} className={cx("mt-1.5 text-sm", error ? "text-bad" : "text-soft")}>{error || hint}</p>}
    </div>
  );
}

export function Check({ checked, onChange, children, disabled }: { checked: boolean; onChange: (v: boolean) => void; children: React.ReactNode; disabled?: boolean }) {
  return (
    <label className={cx("flex items-start gap-2.5", disabled && "opacity-60")}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 size-4.5 shrink-0 accent-brand" />
      <span>{children}</span>
    </label>
  );
}
export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)}
      className={cx("relative h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-50", checked ? "bg-brand" : "bg-soft/45")}>
      <span className={cx("absolute top-0.5 left-0.5 size-5 rounded-full bg-white transition-transform", checked && "translate-x-5")} />
    </button>
  );
}
export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: [T, string][]; label: string }) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded-lg border border-line bg-paper p-0.5">
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          className={cx("min-h-9 rounded-md px-3 text-sm font-medium whitespace-nowrap", value === key ? "bg-brand-pale text-brand-dark" : "text-soft hover:text-ink")}>
          {text}
        </button>
      ))}
    </div>
  );
}

export function Modal({ title, onClose, children, footer, wide }: { title: string; onClose: () => void; children: React.ReactNode; footer?: React.ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current!;
    if (!dialog.open) dialog.showModal();
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }}
      className={cx("flex max-h-[min(92dvh,54rem)] w-[calc(100vw-1.5rem)] flex-col rounded-2xl bg-paper p-0 shadow-2xl", wide ? "max-w-3xl" : "max-w-lg")}>
      <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-3.5">
        <h2 id={id} className="text-lg">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Fechar" className="grid size-9 place-items-center rounded-lg text-soft hover:bg-mist"><X className="size-5" /></button>
      </div>
      <div className="overflow-y-auto px-5 py-5">{children}</div>
      {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3.5">{footer}</div>}
    </dialog>
  );
}

export function Confirm({ title, text, action, onConfirm, onClose, busy, danger }: { title: string; text: React.ReactNode; action: string; onConfirm: () => void; onClose: () => void; busy?: boolean; danger?: boolean }) {
  return (
    <Modal title={title} onClose={onClose} footer={<>
      <Button variant="secondary" onClick={onClose}>Voltar</Button>
      <Button variant={danger ? "danger" : "primary"} busy={busy} onClick={onConfirm}>{action}</Button>
    </>}>{text}</Modal>
  );
}

const TONES = { good: "bg-good-pale text-good", warn: "bg-warn-pale text-warn", bad: "bg-bad-pale text-bad", brand: "bg-brand-pale text-brand-dark", lilac: "bg-lilac-pale text-lilac", plain: "bg-mist text-soft" };
export const Badge = ({ tone = "plain", children }: { tone?: keyof typeof TONES; children: React.ReactNode }) => (
  <span className={cx("inline-flex items-center rounded-md px-2 py-0.5 text-sm font-medium whitespace-nowrap", TONES[tone])}>{children}</span>
);
export const SessionBadge = ({ status }: { status: string }) => (
  <Badge tone={({ scheduled: "brand", completed: "good", no_show: "warn" } as const)[status as "scheduled"] ?? "plain"}>{STATUS[status]}</Badge>
);
export const PaymentBadge = ({ status }: { status: string }) => (
  <Badge tone={({ paid: "good", pending: "warn", overdue: "bad", refunded: "lilac" } as const)[status as "paid"] ?? "plain"}>{PAYMENT[status]}</Badge>
);

export const Card = ({ title, action, children, className, flush }: { title?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; className?: string; flush?: boolean }) => (
  <section className={cx("min-w-0 rounded-xl border border-line bg-paper", className)}>
    {(title || action) && (
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-4 pb-1">
        {title && <h2 className="text-base">{title}</h2>}{action}
      </div>
    )}
    <div className={flush ? "pt-2" : "px-5 pt-3 pb-5"}>{children}</div>
  </section>
);
export const PageHead = ({ title, text, children }: { title: string; text?: React.ReactNode; children?: React.ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
    <div className="min-w-0">
      <h1 className="text-[1.65rem]">{title}</h1>
      {text && <p className="mt-1 max-w-[65ch] text-soft">{text}</p>}
    </div>
    {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
  </div>
);
export const Empty = ({ title, text, children }: { title: string; text?: string; children?: React.ReactNode }) => (
  <div className="px-5 py-10 text-center">
    <p className="font-medium">{title}</p>
    {text && <p className="mx-auto mt-1 max-w-[46ch] text-soft">{text}</p>}
    {children && <div className="mt-4 flex justify-center gap-2">{children}</div>}
  </div>
);
export const Notice = ({ tone = "brand", children, className }: { tone?: "brand" | "warn" | "bad" | "good" | "lilac"; children: React.ReactNode; className?: string }) => (
  <div className={cx("rounded-lg px-4 py-3", TONES[tone], className)}>{children}</div>
);
export function Loading({ rows = 4 }: { rows?: number }) {
  return <div aria-label="Carregando" className="space-y-3 p-5">{Array.from({ length: rows }, (_, i) => <div key={i} className="h-5 animate-pulse rounded bg-line/70" style={{ width: `${92 - i * 11}%` }} />)}</div>;
}
/** Mostra carregamento, erro com nova tentativa, ou o conteúdo. */
export function Query<T>({ q, children, rows }: { q: { data?: T; error: Error | null; refetch: () => any }; children: (data: T) => React.ReactNode; rows?: number }) {
  if (q.data !== undefined) return <>{children(q.data)}</>;
  if (q.error) return <Empty title="Não foi possível carregar" text={q.error.message}><Button variant="secondary" onClick={() => q.refetch()}>Tentar de novo</Button></Empty>;
  return <Loading rows={rows} />;
}

export const Table = ({ head, children, right = [] }: { head: string[]; children: React.ReactNode; right?: number[] }) => (
  <div className="relative overflow-x-auto">
    <table className="w-full min-w-max text-left">
      <thead><tr className="border-b border-line text-sm text-soft">{head.map((h, i) => <th key={i} scope="col" className={cx("px-4 py-2.5 font-medium whitespace-nowrap first:pl-5 last:pr-5", right.includes(i) && "text-right")}>{h || <span className="sr-only">Ações</span>}</th>)}</tr></thead>
      <tbody className="nums [&_td]:px-4 [&_td]:py-3 [&_td:first-child]:pl-5 [&_td:last-child]:pr-5 [&_tr:not(:last-child)]:border-b [&_tr]:border-line">{children}</tbody>
    </table>
  </div>
);
export function Pager({ page, size, total, onPage }: { page: number; size: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.ceil(total / size);
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3 text-soft">
      <span>Página {page} de {pages}</span>
      <span className="flex gap-2">
        <Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>Anterior</Button>
        <Button variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>Próxima</Button>
      </span>
    </div>
  );
}
export const Figure = ({ label, value, note, tone }: { label: string; value: React.ReactNode; note?: React.ReactNode; tone?: "bad" }) => (
  <div className="min-w-0">
    <dt className="text-sm text-soft">{label}</dt>
    <dd className={cx("nums mt-0.5 font-display text-[1.35rem] leading-tight font-semibold", tone === "bad" && "text-bad")}>{value}</dd>
    {note && <dd className="mt-0.5 text-sm text-soft">{note}</dd>}
  </div>
);
export const Avatar = ({ name, color }: { name: string; color?: number }) => (
  <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-pale text-sm font-semibold text-brand-dark" style={color === undefined ? undefined : { background: `color-mix(in srgb, var(--prof-${color % 6}) 16%, white)`, color: `color-mix(in srgb, var(--prof-${color % 6}) 70%, black)` }}>
    {name.split(" ").filter((_, i, a) => i === 0 || i === a.length - 1).map((p) => p[0]).join("").toUpperCase()}
  </span>
);

export function HoursEditor({ value, onChange }: { value: Hours; onChange: (v: Hours) => void }) {
  const set = (day: string, ranges: [string, string][]) => onChange({ ...value, [day]: ranges });
  return (
    <div className="divide-y divide-line">
      {WEEKDAYS.map((name, i) => {
        const day = String(i), ranges = value[day] ?? [];
        return (
          <div key={day} className="flex flex-wrap items-start gap-x-4 gap-y-2 py-3">
            <div className="flex w-32 items-center gap-3 pt-2">
              <Switch label={`Atendimento: ${name}`} checked={ranges.length > 0} onChange={(on) => set(day, on ? [["08:00", "12:00"], ["13:00", "18:00"]] : [])} />
              <span className={ranges.length ? "" : "text-soft"}>{name}</span>
            </div>
            <div className="flex flex-1 flex-wrap items-center gap-x-4 gap-y-2">
              {!ranges.length && <span className="pt-2 text-soft">Sem atendimento</span>}
              {ranges.map((r, n) => (
                <span key={n} className="flex items-center gap-1.5">
                  <Input type="time" aria-label={`${name}, início`} className="!w-28" value={r[0]} onChange={(e) => set(day, ranges.map((x, k) => (k === n ? [e.target.value, x[1]] : x)))} />
                  <span className="text-soft">às</span>
                  <Input type="time" aria-label={`${name}, fim`} className="!w-28" value={r[1]} onChange={(e) => set(day, ranges.map((x, k) => (k === n ? [x[0], e.target.value] : x)))} />
                  <button type="button" aria-label="Remover período" className="grid size-9 place-items-center rounded-lg text-soft hover:bg-mist" onClick={() => set(day, ranges.filter((_, k) => k !== n))}><X className="size-4" /></button>
                </span>
              ))}
              {ranges.length > 0 && ranges.length < 4 && <Button variant="ghost" className="px-2" onClick={() => set(day, [...ranges, [ranges.at(-1)![1], "20:00"]])}>Adicionar período</Button>}
            </div>
          </div>
        );
      })}
    </div>
  );
}

"use client";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Button, Card, Empty, Notice, PaymentBadge, Query } from "@/components/ui";
import { api } from "@/lib/api";
import { GATEWAY, METHOD, brl, date } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
export default function Page() { return <Suspense><Payments /></Suspense>; }
function Payments() {
  const done = useSearchParams().has("pagamento"), q = useApi("/portal/payments", undefined, { poll: done ? 5_000 : undefined });
  const pay = useAction((v: { id: string; provider: string }) => api.post(`/portal/payments/${v.id}/checkout`, { provider: v.provider }), { onDone: (r) => window.location.assign(r.url) });
  return <Query q={q}>{(d) => <div className="space-y-5">
    <h1 className="text-xl">Pagamentos</h1>
    {done && <Notice>Pagamento enviado. A confirmação aparece aqui assim que o provedor avisar.</Notice>}
    {d.open_cents > 0 && <p>Em aberto até hoje: <b className="nums font-semibold">{brl(d.open_cents)}</b></p>}
    <Card flush>{d.items.length ? <ul className="divide-y divide-line">{d.items.map((p: any) => { const open = ["pending", "overdue"].includes(p.status); return (
      <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5"><span className="nums"><b className="block font-medium">Sessão de {date(p.session_at)}</b><span className="text-soft">{brl(p.amount_cents)}{p.paid_on && `, pago em ${date(p.paid_on)}${p.method ? ` (${METHOD[p.method]})` : ""}`}</span></span>
        <span className="flex flex-wrap items-center gap-2"><PaymentBadge status={p.status} />{open && d.providers.map((x: string) => <Button key={x} variant="secondary" disabled={pay.isPending} onClick={() => pay.mutate({ id: p.id, provider: x })}>Pagar com {GATEWAY[x]}</Button>)}</span></li>); })}</ul> : <Empty title="Nenhum pagamento" />}</Card>
    {!d.providers.length && d.open_cents > 0 && <p className="text-soft">Combine a forma de pagamento com o consultório.</p>}
  </div>}</Query>;
}

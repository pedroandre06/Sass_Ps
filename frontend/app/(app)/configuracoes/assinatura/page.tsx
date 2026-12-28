"use client";
import { Check } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Badge, Button, Card, Confirm, Modal, Notice, Query, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { GATEWAY, brl, moment } from "@/lib/format";
import { planItems } from "@/lib/plans";
import { useAction, useApi } from "@/lib/hooks";

export default function Page() { return <Suspense><Billing /></Suspense>; }
function Billing() {
  const q = useApi("/billing"), done = useSearchParams().has("assinatura");
  const [pick, setPick] = useState<any>(null), [canceling, setCanceling] = useState(false);
  const change = useAction((plan: string) => api.post("/billing/plan", { plan }), { done: "Plano alterado." });
  const checkout = useAction((v: { plan: string; provider: string }) => api.post("/billing/checkout", v), { onDone: (r) => window.location.assign(r.url) });
  const cancel = useAction(() => api.post("/billing/cancel"), { done: "Renovação cancelada.", onDone: () => setCanceling(false) });
  return <Query q={q}>{(b) => {
    const current = b.plans.find((p: any) => p.code === b.plan), end = b.ends_at && moment(b.ends_at).split(",")[0];
    return <div className="max-w-5xl space-y-5">
      {done && b.state === "trial" && <Notice>Estamos aguardando a confirmação do pagamento. Costuma levar menos de um minuto.</Notice>}
      <Card><div className="flex flex-wrap items-center justify-between gap-4 pt-2"><div><h2 className="text-lg">Plano {current.name} <Badge tone={b.state === "blocked" ? "bad" : b.state === "grace" ? "warn" : b.state === "trial" ? "brand" : "good"}>{{ trial: "Teste gratuito", active: "Ativo", grace: "Vencido", blocked: "Bloqueado para edição" }[b.state as string]}</Badge></h2>
        <p className="nums mt-1 text-soft">{b.state === "blocked" ? "Você continua consultando e exportando seus dados." : b.status === "trial" ? `Teste até ${end}.` : b.renewing ? `Renova em ${end}, por ${GATEWAY[b.provider]}.` : end ? `Válido até ${end}, sem renovação automática.` : ""} {b.usage.patients} pacientes ativos{current.max_patients ? ` de ${current.max_patients}` : ""}, {b.usage.professionals} {b.usage.professionals === 1 ? "profissional" : "profissionais"}.</p></div>
        {b.renewing && <Button variant="ghost" className="!text-bad" onClick={() => setCanceling(true)}>Cancelar renovação</Button>}</div></Card>
      <div className="grid gap-5 md:grid-cols-3">{b.plans.map((p: any) => (
        <section key={p.code} className={cx("flex flex-col rounded-xl border bg-paper p-5", p.code === b.plan ? "border-brand" : "border-line")}>
          <h3 className="text-lg">{p.name}</h3><p className="text-soft">{p.description}</p><p className="nums my-4"><b className="font-display text-2xl font-semibold">{brl(p.price_cents)}</b> <span className="text-soft">por mês</span></p>
          <ul className="mb-5 flex-1 space-y-1.5">{planItems(p).map((x) => <li key={x} className="flex gap-2"><Check className="mt-0.5 size-4.5 shrink-0 text-good" />{x}</li>)}</ul>
          {b.renewing ? (p.code === b.plan ? <Button disabled variant="secondary">Plano atual</Button> : <Button variant="secondary" busy={change.isPending} onClick={() => change.mutate(p.code)}>Mudar para {p.name}</Button>)
            : <div className="space-y-2">{b.status === "trial" && p.code !== b.plan && <Button variant="secondary" className="w-full" busy={change.isPending} onClick={() => change.mutate(p.code)}>Testar este plano</Button>}{b.providers.length > 0 && <Button className="w-full" onClick={() => setPick(p)}>Assinar {p.name}</Button>}</div>}
        </section>))}</div>
      {!b.providers.length && !b.renewing && <Notice>A cobrança online ainda não está ligada nesta instalação. Fale com o suporte para assinar.</Notice>}
      {pick && <Modal title={`Assinar o plano ${pick.name}`} onClose={() => setPick(null)}><p className="mb-4">{brl(pick.price_cents)} por mês, com renovação automática. Você pode cancelar quando quiser.</p><div className="flex flex-wrap gap-2">{b.providers.map((x: string) => <Button key={x} busy={checkout.isPending} onClick={() => checkout.mutate({ plan: pick.code, provider: x })}>Pagar com {GATEWAY[x]}</Button>)}</div></Modal>}
      {canceling && <Confirm danger title="Cancelar renovação" action="Cancelar renovação" busy={cancel.isPending} onClose={() => setCanceling(false)} onConfirm={() => cancel.mutate()} text={`Você usa tudo normalmente até ${end}. Depois disso, seus dados ficam disponíveis para consulta e exportação.`} />}
    </div>;
  }}</Query>;
}

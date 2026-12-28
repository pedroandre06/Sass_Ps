"use client";
import { Check } from "lucide-react";
import { brl } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { planItems, type Plan } from "@/lib/plans";
import { LinkButton, Loading } from "./ui";
export function PlanCards() {
  const { data, error } = useApi<Plan[]>("/plans");
  if (error) return <p className="text-soft">Não foi possível carregar os planos agora.</p>;
  if (!data) return <Loading />;
  return <div className="grid overflow-hidden rounded-2xl border border-line bg-paper md:grid-cols-3">{data.map((p, i) => (
    <section key={p.code} className={`flex flex-col p-6 sm:p-7 ${i ? "border-t border-line md:border-t-0 md:border-l" : ""}`}><h3 className="text-xl">{p.name}</h3><p className="mt-1 text-soft">{p.description}</p><p className="nums my-5"><b className="font-display text-3xl font-semibold">{brl(p.price_cents)}</b> <span className="text-soft">por mês</span></p><ul className="mb-7 flex-1 space-y-2">{planItems(p).map((x) => <li key={x} className="flex gap-2"><Check className="mt-0.5 size-4.5 shrink-0 text-good" />{x}</li>)}</ul><LinkButton variant="secondary" href={`/criar-conta?plano=${p.code}`}>Testar o {p.name}</LinkButton></section>))}</div>;
}

"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/logo";
import { useLogout } from "@/components/shell";
import { Badge, Button, Card, Check, Empty, Field, Figure, Input, Loading, Modal, MoneyInput, Query, Select, Table, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { brl, date } from "@/lib/format";
import { useAction, useApi, useDebounced, useMe } from "@/lib/hooks";
import { FEATURES, planItems, type Plan } from "@/lib/plans";

const STATE: Record<string, ["good" | "warn" | "bad" | "brand", string]> = { trial: ["brand", "Em teste"], active: ["good", "Ativa"], grace: ["warn", "Vencida"], blocked: ["bad", "Bloqueada"] };
export default function Page() {
  const { data: me, error } = useMe(), router = useRouter(), logout = useLogout();
  useEffect(() => { if (error?.status === 401) router.replace("/entrar"); if (me && me.role !== "platform") router.replace("/painel"); }, [me, error, router]);
  if (me?.role !== "platform") return <Loading />;
  return <div className="mx-auto max-w-6xl px-4 pb-16 sm:px-8"><header className="flex items-center justify-between py-5"><Logo /><Button variant="ghost" onClick={logout}>Sair</Button></header><Panel /></div>;
}
function Panel() {
  const [search, setSearch] = useState(""), term = useDebounced(search);
  const sum = useApi("/platform/overview"), list = useApi<any[]>("/platform/clinics", { search: term }), plans = useApi<Plan[]>("/plans");
  const [clinic, setClinic] = useState<any>(null), [plan, setPlan] = useState<Plan | null>(null);
  return (
    <main className="space-y-5"><h1 className="text-[1.65rem]">Painel da plataforma</h1>
      <Card><Query q={sum} rows={2}>{(s) => <dl className="grid grid-cols-2 gap-5 pt-1 md:grid-cols-5"><Figure label="Clínicas" value={s.clinics} note={`${s.new_this_month} neste mês`} /><Figure label="Em teste" value={s.trial} /><Figure label="Pagantes" value={s.paying} /><Figure label="Bloqueadas" value={s.blocked} /><Figure label="Receita mensal" value={brl(s.mrr_cents)} note="soma dos planos pagos" /></dl>}</Query></Card>
      <Card flush title="Clínicas" action={<Input type="search" aria-label="Buscar clínica" placeholder="Nome da clínica" className="!w-56" value={search} onChange={(e) => setSearch(e.target.value)} />}><Query q={list}>{(d) => d.length ? <Table head={["Clínica", "Titular", "Plano", "Situação", "Validade", "Uso", ""]}>{d.map((c) => <tr key={c.id}><td><b className="block font-medium">{c.name}</b><span className="text-sm text-soft">desde {date(c.created_at)}</span></td><td>{c.owner?.name}<span className="block text-sm text-soft">{c.owner?.email}</span></td><td>{plans.data?.find((p) => p.code === c.plan)?.name}</td><td>{c.suspended ? <Badge tone="bad">Suspensa</Badge> : <Badge tone={STATE[c.state][0]}>{STATE[c.state][1]}</Badge>}</td><td>{c.ends_at && date(c.ends_at)}</td><td className="text-sm text-soft">{c.professionals} prof., {c.patients} pac.<br />{c.sessions_30d} sessões em 30 dias</td><td><button type="button" className="font-medium text-brand hover:underline" onClick={() => setClinic(c)}>Gerenciar</button></td></tr>)}</Table> : <Empty title="Nenhuma clínica" text="Os novos cadastros aparecem aqui." />}</Query></Card>
      <h2 className="pt-3 text-lg">Planos</h2>
      <div className="grid gap-5 md:grid-cols-3">{plans.data?.map((p) => <Card key={p.code} title={p.name} action={<button type="button" className="font-medium text-brand hover:underline" onClick={() => setPlan(p)}>Editar</button>}><p className="nums mb-3 font-display text-xl font-semibold">{brl(p.price_cents)}</p><ul className="space-y-1 text-soft">{planItems(p).map((x) => <li key={x}>{x}</li>)}</ul></Card>)}</div>
      {clinic && <ClinicModal c={clinic} plans={plans.data ?? []} onClose={() => setClinic(null)} />}{plan && <PlanModal plan={plan} onClose={() => setPlan(null)} />}
    </main>
  );
}
function ClinicModal({ c, plans, onClose }: { c: any; plans: Plan[]; onClose: () => void }) {
  const [f, setF] = useState({ plan: c.plan, status: c.status, until: (c.ends_at ?? new Date().toISOString()).slice(0, 10) });
  const save = useAction(() => api.put(`/platform/clinics/${c.id}/subscription`, f), { done: "Assinatura atualizada.", onDone: onClose });
  const suspend = useAction(() => api.put(`/platform/clinics/${c.id}/suspension`, { suspended: !c.suspended }), { done: c.suspended ? "Clínica reativada." : "Clínica suspensa.", onDone: onClose });
  return <Modal title={c.name} onClose={onClose} footer={<><Button variant="ghost" className={c.suspended ? "" : "!text-bad"} busy={suspend.isPending} onClick={() => suspend.mutate()}>{c.suspended ? "Reativar clínica" : "Suspender clínica"}</Button><Button busy={save.isPending} onClick={() => save.mutate()}>Salvar</Button></>}>
    <div className="grid gap-4 sm:grid-cols-2"><Field label="Plano"><Select value={f.plan} onChange={(e) => setF({ ...f, plan: e.target.value })}>{plans.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}</Select></Field><Field label="Situação"><Select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="trial">Em teste</option><option value="active">Ativa</option><option value="past_due">Pagamento em atraso</option><option value="canceled">Cancelada</option></Select></Field><Field label="Válida até"><Input type="date" value={f.until} onChange={(e) => setF({ ...f, until: e.target.value })} /></Field></div>
    <p className="mt-4 text-soft">Use para registrar vendas fora da cobrança automática. {c.provider && "Esta clínica assina por um provedor de pagamento, que pode sobrescrever a mudança no próximo aviso."}</p></Modal>;
}
function PlanModal({ plan, onClose }: { plan: Plan; onClose: () => void }) {
  const [f, setF] = useState(plan);
  const save = useAction(() => api.put(`/platform/plans/${plan.code}`, f), { done: "Plano atualizado.", onDone: onClose });
  const limit = (key: "max_patients" | "max_professionals", label: string) => <Field label={label} hint="Vazio: sem limite"><Input type="number" min={1} value={f[key] ?? ""} onChange={(e) => setF({ ...f, [key]: e.target.value ? Number(e.target.value) : null })} /></Field>;
  return <Modal title={`Editar plano ${plan.name}`} onClose={onClose} footer={<Button busy={save.isPending} onClick={() => save.mutate()}>Salvar plano</Button>}><div className="grid gap-4 sm:grid-cols-2"><Field label="Nome"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field><Field label="Preço mensal"><MoneyInput value={f.price_cents} onChange={(price_cents) => setF({ ...f, price_cents })} /></Field>{limit("max_professionals", "Profissionais")}{limit("max_patients", "Pacientes ativos")}<Field label="Descrição" className="sm:col-span-2"><Textarea rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field><fieldset className="space-y-2 sm:col-span-2"><legend className="mb-2 font-medium">Recursos</legend>{Object.entries(FEATURES).map(([k, v]) => <Check key={k} checked={f.features.includes(k)} onChange={(on) => setF({ ...f, features: on ? [...f.features, k] : f.features.filter((x) => x !== k) })}>{v}</Check>)}</fieldset></div><p className="mt-4 text-soft">Na Stripe, o valor cobrado é o do preço cadastrado lá. Mude nos dois lugares.</p></Modal>;
}

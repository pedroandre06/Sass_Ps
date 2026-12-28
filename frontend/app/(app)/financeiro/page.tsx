"use client";
import { ChevronLeft, ChevronRight, Copy } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { PaymentModal } from "@/components/session";
import { Button, Card, Empty, Figure, Input, Modal, PageHead, Pager, PaymentBadge, Query, Segmented, Select, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { GATEWAY, METHOD, addMonths, brl, capital, date, monthEnd, monthName, phone } from "@/lib/format";
import { useAction, useApi, useDebounced, useMe, useProfessionals, type Me, type Pay } from "@/lib/hooks";

export default function Page() { const { data: me } = useMe(); return me ? <Finance me={me} /> : null; }

function Finance({ me }: { me: Me }) {
  const { data: profs } = useProfessionals();
  const [month, setMonth] = useState(`${me.clinic.today.slice(0, 7)}-01`), [all, setAll] = useState(false), [status, setStatus] = useState(""), [prof, setProf] = useState(""), [search, setSearch] = useState(""), [page, setPage] = useState(1);
  const [pay, setPay] = useState<Pay | null>(null), [link, setLink] = useState<Pay | null>(null);
  const term = useDebounced(search);
  useEffect(() => setPage(1), [month, all, status, prof, term]);
  const sum = useApi("/finance/summary", { month, professional_id: prof }), debtors = useApi<any[]>("/finance/debtors"), providers = useApi<string[]>("/payment-providers");
  const q = useApi("/payments", { ...(all ? {} : { start: month, end: monthEnd(month) }), status, professional_id: prof, search: term, page });
  return (
    <>
      <PageHead title="Financeiro">
        {me.role !== "psychologist" && (profs?.length ?? 0) > 1 && <Select aria-label="Profissional" className="!w-auto" value={prof} onChange={(e) => setProf(e.target.value)}><option value="">Todos os profissionais</option>{profs!.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>}
        <span className="flex items-center rounded-lg border border-line bg-paper"><button type="button" aria-label="Mês anterior" className="grid size-10 place-items-center" onClick={() => setMonth(addMonths(month, -1))}><ChevronLeft className="size-5" /></button><span className="min-w-40 text-center font-medium">{capital(monthName(month))}</span><button type="button" aria-label="Próximo mês" className="grid size-10 place-items-center" onClick={() => setMonth(addMonths(month, 1))}><ChevronRight className="size-5" /></button></span>
      </PageHead>
      <Card className="mb-5"><Query q={sum} rows={2}>{(s) => (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-5 pt-1 lg:grid-cols-4">
          {s.received_cents !== undefined && <Figure label="Recebido no mês" value={brl(s.received_cents)} note="pela data do pagamento" />}<Figure label="A receber no mês" value={brl(s.receivable_cents)} note="sessões do mês ainda não pagas" />
          <Figure label="Em atraso, no total" value={brl(s.open.overdue_cents)} tone={s.open.overdue_cents ? "bad" : undefined} note={`${s.open.overdue_count} ${s.open.overdue_count === 1 ? "sessão" : "sessões"}`} />{s.year_cents !== undefined && <Figure label={`Recebido em ${month.slice(0, 4)}`} value={brl(s.year_cents)} />}
        </dl>)}</Query></Card>
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_17rem]">
        <Card flush title="Cobranças" action={<div className="flex flex-wrap gap-2 py-1"><Input type="search" aria-label="Filtrar por paciente" placeholder="Paciente" className="!w-44" value={search} onChange={(e) => setSearch(e.target.value)} /><Segmented label="Período" value={all ? "all" : "month"} onChange={(v) => setAll(v === "all")} options={[["month", "Mês"], ["all", "Tudo"]]} /><Select aria-label="Situação" className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Todas as situações</option><option value="paid">Pago</option><option value="pending">Pendente</option><option value="overdue">Atrasado</option><option value="canceled">Cancelado</option><option value="refunded">Reembolsado</option></Select></div>}>
          <Query q={q}>{(d) => d.items.length ? <>
            <Table head={["Sessão", "Paciente", "Valor", "Situação", "Forma", ""]} right={[2]}>{d.items.map((p: Pay) => (
              <tr key={p.id}><td>{date(p.session_at)}</td><td><Link href={`/pacientes/${p.patient.id}`} className="font-medium hover:underline">{p.patient.name}</Link></td><td className="text-right">{brl(p.amount_cents)}</td><td><PaymentBadge status={p.status} /></td><td className="text-soft">{p.method && METHOD[p.method]}{p.paid_on && `, ${date(p.paid_on)}`}</td>
                <td className="text-right">{["pending", "overdue"].includes(p.status) && !!providers.data?.length && <button type="button" className="mr-4 font-medium text-brand hover:underline" onClick={() => setLink(p)}>Gerar link</button>}<button type="button" className="font-medium text-brand hover:underline" onClick={() => setPay(p)}>{["pending", "overdue"].includes(p.status) ? "Registrar" : "Editar"}</button></td></tr>))}</Table>
            <p className="nums border-t border-line px-5 py-3 text-soft">{d.total} {d.total === 1 ? "cobrança" : "cobranças"}, somando {brl(d.total_cents)}</p><Pager {...d} onPage={setPage} />
          </> : <Empty title="Nenhuma cobrança neste filtro" text="Cada sessão agendada cria uma cobrança com vencimento no dia da sessão." />}</Query>
        </Card>
        <Card flush title="Pacientes em atraso"><Query q={debtors}>{(d) => d.length ? <ul className="divide-y divide-line">{d.map((x) => <li key={x.patient_id} className="px-5 py-3"><div className="flex justify-between gap-3"><Link href={`/pacientes/${x.patient_id}`} className="min-w-0 truncate font-medium hover:underline">{x.name}</Link><b className="nums font-semibold text-bad">{brl(x.total_cents)}</b></div><p className="nums text-sm text-soft">{x.count} {x.count === 1 ? "sessão" : "sessões"}, desde {date(x.oldest)}{x.whatsapp && <span className="block">{phone(x.whatsapp)}</span>}</p></li>)}</ul> : <Empty title="Ninguém em atraso" />}</Query></Card>
      </div>
      {pay && <PaymentModal payment={pay} onClose={() => setPay(null)} />}
      {link && <LinkModal p={link} providers={providers.data!} onClose={() => setLink(null)} />}
    </>
  );
}

function LinkModal({ p, providers, onClose }: { p: Pay; providers: string[]; onClose: () => void }) {
  const [url, setUrl] = useState("");
  const make = useAction((provider: string) => api.post(`/payments/${p.id}/checkout`, { provider }), { onDone: (r) => setUrl(r.url) });
  return (
    <Modal title={`Link de pagamento, ${brl(p.amount_cents)}`} onClose={onClose}>
      {url ? <><p className="mb-3">Envie para {p.patient.name}. Quando o pagamento for confirmado, a cobrança muda para Pago sozinha.</p><Input readOnly value={url} onFocus={(e) => e.target.select()} /><Button className="mt-3" onClick={() => navigator.clipboard.writeText(url)}><Copy className="size-4" />Copiar link</Button></>
        : <><p className="mb-4">Escolha onde o paciente vai pagar.</p><div className="flex flex-wrap gap-2">{providers.map((x) => <Button key={x} variant="secondary" busy={make.isPending} onClick={() => make.mutate(x)}>{GATEWAY[x]}</Button>)}</div></>}
    </Modal>
  );
}

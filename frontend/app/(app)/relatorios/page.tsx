"use client";
import { FileSpreadsheet, FileText } from "lucide-react";
import { useState } from "react";
import { C, MonthChart } from "@/components/charts";
import { Feature } from "@/components/shell";
import { Button, Card, Figure, Input, PageHead, Query, Select, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { addMonths, brl, brlShort, date, monthEnd, percent } from "@/lib/format";
import { useAction, useApi, useMe, useProfessionals, type Me } from "@/lib/hooks";

export default function Page() {
  const { data: me } = useMe();
  return <><PageHead title="Relatórios" /><Feature name="reports" title="Relatórios fazem parte do plano Profissional" text="Compare meses, veja faltas e exporte para PDF ou Excel.">{me && <Report me={me} />}</Feature></>;
}

function Report({ me }: { me: Me }) {
  const now = `${me.clinic.today.slice(0, 7)}-01`, year = now.slice(0, 4);
  const PERIODS: Record<string, [string, string, string]> = {
    month: ["Este mês", now, monthEnd(now)], last: ["Mês passado", addMonths(now, -1), monthEnd(addMonths(now, -1))], quarter: ["Últimos 3 meses", addMonths(now, -2), monthEnd(now)],
    year: [`Ano de ${year}`, `${year}-01-01`, `${year}-12-31`], lastYear: [`Ano de ${Number(year) - 1}`, `${Number(year) - 1}-01-01`, `${Number(year) - 1}-12-31`],
  };
  const { data: profs } = useProfessionals();
  const [period, setPeriod] = useState("month"), [range, setRange] = useState([now, monthEnd(now)]), [prof, setProf] = useState("");
  const [start, end] = period === "custom" ? range : PERIODS[period].slice(1);
  const params = { start, end, professional_id: prof };
  const q = useApi(start && end && start <= end ? "/reports" : null, params);
  const save = useAction((format: string) => api.download(`/reports/export?${new URLSearchParams({ start, end, format, ...(prof && { professional_id: prof }) })}`, `relatorio-${start}-a-${end}.${format}`));
  return (
    <>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Select aria-label="Período" className="!w-auto" value={period} onChange={(e) => setPeriod(e.target.value)}>{Object.entries(PERIODS).map(([k, [v]]) => <option key={k} value={k}>{v}</option>)}<option value="custom">Escolher datas</option></Select>
        {period === "custom" && <span className="flex items-center gap-2"><Input type="date" aria-label="Início" value={range[0]} onChange={(e) => setRange([e.target.value, range[1]])} /><span className="text-soft">a</span><Input type="date" aria-label="Fim" value={range[1]} onChange={(e) => setRange([range[0], e.target.value])} /></span>}
        {me.role === "admin" && (profs?.length ?? 0) > 1 && <Select aria-label="Profissional" className="!w-auto" value={prof} onChange={(e) => setProf(e.target.value)}><option value="">Todos os profissionais</option>{profs!.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>}
        <span className="flex gap-2 sm:ml-auto"><Button variant="secondary" busy={save.isPending} onClick={() => save.mutate("pdf")}><FileText className="size-4.5" />PDF</Button><Button variant="secondary" busy={save.isPending} onClick={() => save.mutate("xlsx")}><FileSpreadsheet className="size-4.5" />Excel</Button></span>
      </div>
      <Query q={q} rows={8}>{(r) => <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Financeiro"><dl className="grid grid-cols-2 gap-x-4 gap-y-5"><Figure label="Recebido no período" value={brl(r.received_cents)} /><Figure label={`Recebido em ${r.year}`} value={brl(r.year_cents)} /><Figure label="Pendente até hoje" value={brl(r.open.due_cents)} /><Figure label="Em atraso" value={brl(r.open.overdue_cents)} tone={r.open.overdue_cents ? "bad" : undefined} /></dl></Card>
        <Card title="Atendimento"><dl className="grid grid-cols-2 gap-x-4 gap-y-5 sm:grid-cols-3"><Figure label="Realizadas" value={r.sessions.completed} /><Figure label="Canceladas" value={r.sessions.canceled} /><Figure label="Faltas" value={r.sessions.no_show} /><Figure label="Comparecimento" value={percent(r.sessions.attendance_rate)} /><Figure label="Pacientes ativos" value={r.patients.active} /><Figure label="Pacientes novos" value={r.patients.new} /></dl></Card>
        {r.months.length > 1 && <><Card title="Recebido e pendente"><MonthChart label="Recebido e pendente por mês" rows={r.months} series={[{ key: "received_cents", name: "Recebido", color: C.a }, { key: "pending_cents", name: "Pendente", color: C.b }]} format={brl} short={brlShort} /></Card>
          <Card title="Sessões"><MonthChart label="Sessões por mês" rows={r.months} series={[{ key: "completed", name: "Realizadas", color: C.a }, { key: "canceled", name: "Canceladas", color: C.b }, { key: "no_show", name: "Faltas", color: C.c }]} /></Card></>}
        <Card flush title="Desempenho por profissional" className="lg:col-span-2"><Table head={["Profissional", "Recebido", "Realizadas", "Canceladas", "Faltas", "Comparecimento", "Pacientes ativos"]} right={[1, 2, 3, 4, 5, 6]}>{r.professionals.map((p: any) => <tr key={p.id}><td className="font-medium">{p.name}</td><td className="text-right">{brl(p.received_cents)}</td><td className="text-right">{p.sessions.completed}</td><td className="text-right">{p.sessions.canceled}</td><td className="text-right">{p.sessions.no_show}</td><td className="text-right">{percent(p.sessions.attendance_rate)}</td><td className="text-right">{p.active_patients}</td></tr>)}</Table></Card>
        <p className="text-soft lg:col-span-2">Período de {date(r.start)} a {date(r.end)}. O faturamento soma o que foi pago, na data do pagamento.</p>
      </div>}</Query>
    </>
  );
}

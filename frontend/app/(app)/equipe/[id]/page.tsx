"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ProfessionalHours } from "@/components/professional-hours";
import { Badge, Card, Empty, Figure, PageHead, Query } from "@/components/ui";
import { brl, percent, phone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

export default function Page() {
  const { id } = useParams<{ id: string }>(), q = useApi(`/professionals/${id}`);
  return <Query q={q}>{(p) => <>
    <PageHead title={p.name} text={<>CRP {p.crp}{p.specialty && `, ${p.specialty}`} {!p.active && <Badge>Inativo</Badge>}</>} />
    <div className="grid items-start gap-5 lg:grid-cols-3">
      <Card title="Este mês" className="lg:col-span-2"><dl className="grid grid-cols-2 gap-x-4 gap-y-5 sm:grid-cols-3"><Figure label="Recebido" value={brl(p.month.received_cents)} /><Figure label="Pendente até hoje" value={brl(p.month.open.due_cents)} /><Figure label="Comparecimento" value={percent(p.month.sessions.attendance_rate)} /><Figure label="Realizadas" value={p.month.sessions.completed} /><Figure label="Canceladas" value={p.month.sessions.canceled} /><Figure label="Faltas" value={p.month.sessions.no_show} /></dl></Card>
      <Card title="Contato"><p className="break-words">{p.email}</p><p className="nums text-soft">{phone(p.phone) || "Telefone não informado"}</p></Card>
      <Card title="Horários de atendimento" className="lg:col-span-2"><ProfessionalHours prof={p} /></Card>
      <Card flush title={`Pacientes vinculados (${p.patients.length})`}>{p.patients.length ? <ul className="max-h-96 divide-y divide-line overflow-y-auto">{p.patients.map((x: any) => <li key={x.id}><Link href={`/pacientes/${x.id}`} className="flex justify-between px-5 py-2.5 hover:bg-mist">{x.name}{x.status === "inactive" && <Badge>Inativo</Badge>}</Link></li>)}</ul> : <Empty title="Nenhum paciente" />}</Card>
    </div>
  </>}</Query>;
}

"use client";
import { UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { PatientModal } from "@/components/patient-form";
import { Avatar, Badge, Button, Empty, Input, PageHead, Pager, Query, Segmented, Select, Table } from "@/components/ui";
import { FREQUENCY, brl, hm, phone, shortDay } from "@/lib/format";
import { useApi, useDebounced, useMe, useProfessionals } from "@/lib/hooks";

export default function Page() { return <Suspense><Patients /></Suspense>; }

function Patients() {
  const { data: me } = useMe(), { data: profs } = useProfessionals(), router = useRouter(), params = useSearchParams();
  const [search, setSearch] = useState(""), [status, setStatus] = useState<"active" | "inactive" | "">("active"), [prof, setProf] = useState(""), [page, setPage] = useState(1);
  const [creating, setCreating] = useState(params.has("novo"));
  const term = useDebounced(search);
  useEffect(() => setPage(1), [term, status, prof]);
  const q = useApi("/patients", { search: term, status, professional_id: prof, page });
  return (
    <>
      <PageHead title="Pacientes" text={q.data && `${q.data.total} ${q.data.total === 1 ? "paciente" : "pacientes"} nesta lista`}><Button onClick={() => setCreating(true)}><UserPlus className="size-4.5" />Cadastrar paciente</Button></PageHead>
      <div className="mb-4 flex flex-wrap gap-3">
        <Input type="search" aria-label="Filtrar pacientes" placeholder="Nome, telefone, e-mail ou CPF" className="!w-72 max-w-full" value={search} onChange={(e) => setSearch(e.target.value)} />
        <Segmented label="Situação" value={status} onChange={setStatus} options={[["active", "Ativos"], ["inactive", "Inativos"], ["", "Todos"]]} />
        {me?.role !== "psychologist" && (profs?.length ?? 0) > 1 && <Select aria-label="Profissional" className="!w-auto" value={prof} onChange={(e) => setProf(e.target.value)}><option value="">Todos os profissionais</option>{profs!.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>}
      </div>
      <div className="overflow-hidden rounded-xl border border-line bg-paper">
        <Query q={q}>{(d) => d.items.length ? <>
          <Table head={["Paciente", "Contato", "Profissional", "Próxima sessão", "Frequência", "Em atraso"]} right={[5]}>
            {d.items.map((p: any) => (
              <tr key={p.id} className="relative hover:bg-mist">
                <td><Link href={`/pacientes/${p.id}`} className="flex items-center gap-3 font-medium after:absolute after:inset-0"><Avatar name={p.full_name} color={p.professional.color} />{p.full_name}{p.status === "inactive" && <Badge>Inativo</Badge>}</Link></td>
                <td className="text-soft">{phone(p.whatsapp ?? p.phone) || p.email || "Sem contato"}</td><td className="text-soft">{p.professional.name}</td>
                <td>{p.next_session ? `${shortDay(p.next_session)}, ${hm(p.next_session)}` : <span className="text-soft">Sem sessão marcada</span>}</td><td className="text-soft">{FREQUENCY[p.frequency]}</td>
                <td className="text-right">{p.overdue_cents ? <span className="font-medium text-bad">{brl(p.overdue_cents)}</span> : <span className="text-soft">Em dia</span>}</td>
              </tr>
            ))}
          </Table><Pager {...d} onPage={setPage} />
        </> : term || prof ? <Empty title="Nenhum paciente encontrado" text="Confira a busca ou mude os filtros." /> : <Empty title={status === "inactive" ? "Nenhum paciente inativo" : "Nenhum paciente cadastrado"} text="O cadastro guarda contato, valor da sessão, frequência e autorizações."><Button onClick={() => setCreating(true)}>Cadastrar paciente</Button></Empty>}</Query>
      </div>
      {creating && me && <PatientModal onClose={() => { setCreating(false); if (params.has("novo")) router.replace("/pacientes"); }} onSaved={(id) => router.push(`/pacientes/${id}`)} />}
    </>
  );
}

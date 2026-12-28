"use client";
import Link from "next/link";
import { useState } from "react";
import { Badge, Card, Empty, Input, PageHead, Query, Table } from "@/components/ui";
import { date } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const plain = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
export default function Page() {
  const q = useApi<any[]>("/records"), [text, setText] = useState("");
  return (
    <>
      <PageHead title="Prontuários" text="Conteúdo cifrado, aberto só por você e por colegas que você autorizar. A administração e a recepção não têm acesso." />
      <Input type="search" aria-label="Filtrar prontuários" placeholder="Nome do paciente" className="mb-4 !w-72 max-w-full" value={text} onChange={(e) => setText(e.target.value)} />
      <Card flush><Query q={q}>{(d) => {
        const list = d.filter((p) => plain(p.name).includes(plain(text)));
        return list.length ? <Table head={["Paciente", "Seu último registro", "Vínculo"]}>{list.map((p) => <tr key={p.id} className="relative hover:bg-mist"><td><Link href={`/prontuarios/${p.id}`} className="font-medium after:absolute after:inset-0">{p.name}</Link></td><td className="text-soft">{p.last_entry ? date(p.last_entry) : "Nenhum registro"}</td><td>{p.relation === "responsible" ? <Badge tone="brand">Responsável</Badge> : p.relation === "shared" ? <Badge tone="lilac">Compartilhado com você</Badge> : <Badge>Paciente transferido</Badge>}</td></tr>)}</Table> : <Empty title="Nenhum prontuário" text="Os pacientes sob sua responsabilidade aparecem aqui." />;
      }}</Query></Card>
    </>
  );
}

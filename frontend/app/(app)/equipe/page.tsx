"use client";
import { UserPlus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Avatar, Badge, Button, Card, Check, Field, Input, Modal, Notice, PageHead, PhoneInput, Query, Select, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { ROLE, moment } from "@/lib/format";
import { has, useAction, useApi, useMe } from "@/lib/hooks";

export default function Page() {
  const q = useApi<any[]>("/team"), { data: me } = useMe();
  const [edit, setEdit] = useState<any>(null), [link, setLink] = useState<string | null>(null);
  const resend = useAction((id: string) => api.post(`/team/${id}/invite`), { done: (r) => (r.email_sent ? "Convite reenviado." : undefined), onDone: (r) => setLink(r.link) });
  return (
    <>
      <PageHead title="Equipe" text="Psicólogos veem só os próprios pacientes. A recepção cuida da agenda e dos pagamentos, sem acesso a prontuários.">{has(me, "team") && <Button onClick={() => setEdit({})}><UserPlus className="size-4.5" />Convidar pessoa</Button>}</PageHead>
      {me && !has(me, "team") && <Notice className="mb-5">Para convidar outros profissionais e a recepção, mude para o plano Clínica. <Link href="/configuracoes/assinatura" className="font-medium underline">Ver planos</Link></Notice>}
      <Card flush><Query q={q}>{(d) => <Table head={["Pessoa", "Acesso", "Registro", "Último acesso", ""]}>{d.map((u) => (
        <tr key={u.id}><td><span className="flex items-center gap-3"><Avatar name={u.name} /><span><b className="block font-medium">{u.professional ? <Link href={`/equipe/${u.professional.id}`} className="hover:underline">{u.name}</Link> : u.name}</b><span className="text-sm text-soft">{u.email}</span></span></span></td>
          <td>{ROLE[u.role]} {!u.active && <Badge>Desativado</Badge>}</td><td className="text-soft">{u.professional ? <>CRP {u.professional.crp}{u.professional.specialty && <span className="block text-sm">{u.professional.specialty}</span>}</> : "Não atende"}</td>
          <td className="text-soft">{u.pending ? <Badge tone="warn">Convite pendente</Badge> : u.last_login_at ? moment(u.last_login_at) : "Nunca"}</td>
          <td className="text-right">{u.pending && u.active && <button type="button" className="mr-4 font-medium text-brand hover:underline" onClick={() => resend.mutate(u.id)}>Reenviar convite</button>}<button type="button" className="font-medium text-brand hover:underline" onClick={() => setEdit(u)}>Editar</button></td></tr>))}</Table>}</Query></Card>
      {edit && <Member user={edit} self={edit.id === me?.id} onClose={() => setEdit(null)} onLink={setLink} />}
      {link && <Modal title="Envie o convite" onClose={() => setLink(null)}><p className="mb-3">O envio de e-mail não está configurado ou falhou. Copie o link e mande direto para a pessoa. Ele vale por 7 dias.</p><Input readOnly value={link} onFocus={(e) => e.target.select()} /><Button className="mt-3" onClick={() => navigator.clipboard.writeText(link)}>Copiar link</Button></Modal>}
    </>
  );
}

function Member({ user, self, onClose, onLink }: { user: any; self: boolean; onClose: () => void; onLink: (l: string | null) => void }) {
  const fresh = !user.id;
  const [f, setF] = useState({ name: user.name ?? "", email: user.email ?? "", phone: user.phone ?? "", role: user.role ?? "psychologist", crp: user.professional?.active !== false ? user.professional?.crp ?? "" : "", specialty: user.professional?.specialty ?? "", active: user.active ?? true });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = (v: Partial<typeof f>) => setF({ ...f, ...v });
  const save = useAction(() => { const body = { ...f, crp: f.role === "receptionist" ? null : f.crp || null, specialty: f.specialty || null }; return fresh ? api.post("/team", body) : api.put(`/team/${user.id}`, body); },
    { done: (r) => (fresh ? (r.email_sent ? "Convite enviado por e-mail." : undefined) : "Dados salvos."), onDone: (r) => { onClose(); if (fresh) onLink(r.link); }, onError: (e) => setErrors(e.code === "email_taken" ? { email: e.message } : e.code === "crp_required" || e.code === "crp_taken" ? { crp: e.message } : e.fields) });
  return (
    <Modal title={fresh ? "Convidar pessoa" : `Editar ${user.name}`} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate()}>{fresh ? "Convidar" : "Salvar"}</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nome completo" className="sm:col-span-2" error={errors.name}><Input value={f.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="E-mail" error={errors.email} hint={fresh ? "É o login da pessoa." : undefined}><Input type="email" disabled={!fresh} value={f.email} onChange={(e) => set({ email: e.target.value })} /></Field>
        <Field label="Telefone" error={errors.phone}><PhoneInput value={f.phone} onChange={(phone) => set({ phone })} /></Field>
        <Field label="Nível de acesso" className="sm:col-span-2"><Select disabled={self} value={f.role} onChange={(e) => set({ role: e.target.value })}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        {f.role !== "receptionist" && <><Field label={f.role === "admin" ? "CRP (se também atende)" : "CRP"} error={errors.crp}><Input placeholder="05/12345" value={f.crp} onChange={(e) => set({ crp: e.target.value })} /></Field><Field label="Especialidade"><Input value={f.specialty} onChange={(e) => set({ specialty: e.target.value })} /></Field></>}
        {!fresh && !self && <div className="sm:col-span-2"><Check checked={f.active} onChange={(active) => set({ active })}>Acesso ativo</Check>{!f.active && user.professional && <Notice tone="warn" className="mt-3">Antes de desativar, combine com o profissional a guarda dos prontuários: só ele pode autorizar outro colega a ler os registros que escreveu.</Notice>}</div>}
      </div>
    </Modal>
  );
}

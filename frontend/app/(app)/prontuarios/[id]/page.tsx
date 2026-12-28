"use client";
import { useQueryClient } from "@tanstack/react-query";
import { LockKeyhole, Plus } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge, Button, Card, Check, Empty, Field, Input, Loading, Modal, Notice, PageHead, PasswordInput, Query, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { RECORD, date, hm, longDay } from "@/lib/format";
import { useAction, useApi, useMe, useProfessionals } from "@/lib/hooks";

export default function Page() {
  const { id } = useParams<{ id: string }>(), client = useQueryClient(), { data: me } = useMe();
  const q = useApi(`/records/${id}`);
  const [modal, setModal] = useState<"new" | "share" | "eliminate" | null>(null), [edit, setEdit] = useState<any>(null), [versions, setVersions] = useState<any>(null);
  const pdf = useAction(() => api.download(`/records/${id}/export`, "prontuario.pdf"));
  // Ao sair da tela, o texto decifrado sai também da memória do navegador.
  useEffect(() => () => { client.removeQueries({ predicate: (x) => String(x.queryKey[0]).startsWith("/records/") }); }, [client]);
  if (!me || (!q.data && !q.error)) return <Loading />;
  if (q.error?.code === "records_locked") return <Unlock />;
  if (q.error) return <Empty title="Prontuário indisponível" text={q.error.message} />;
  return (
    <Query q={q}>{(d) => <>
      <PageHead title={`Prontuário de ${d.patient.name}`} text={d.retention_until ? `Seus registros precisam ser guardados pelo menos até ${date(d.retention_until)}.` : undefined}>
        <Button variant="ghost" onClick={async () => { await api.post("/records/unlock/close").catch(() => {}); client.removeQueries({ queryKey: [`/records/${id}`] }); q.refetch(); }}><LockKeyhole className="size-4.5" />Trancar</Button>
        {d.entries.some((e: any) => e.mine) && <><Button variant="secondary" onClick={() => setModal("share")}>Autorizar colega</Button><Button variant="secondary" busy={pdf.isPending} onClick={() => pdf.mutate()}>Cópia para o paciente</Button></>}
        {d.can_write && <Button onClick={() => setModal("new")}><Plus className="size-4.5" />Novo registro</Button>}
      </PageHead>
      {d.hidden > 0 && <Notice className="mb-5">Há {d.hidden} {d.hidden === 1 ? "registro" : "registros"} de outro profissional. Para ler, peça a autorização de quem escreveu.</Notice>}
      {d.entries.length ? <ol className="space-y-4">{d.entries.map((e: any) => (
        <li key={e.id} className="rounded-xl border border-line bg-paper px-5 py-4 sm:px-7 sm:py-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base">{RECORD[e.kind]}, {longDay(e.occurred_on)} de {e.occurred_on.slice(0, 4)}</h2>
            <span className="flex flex-wrap gap-2">{e.restricted && <Badge tone="lilac">Material restrito</Badge>}{!e.mine && <Badge>{e.author.name}, CRP {e.author.crp}</Badge>}</span>
          </div>
          <p className="max-w-[75ch] leading-relaxed break-words whitespace-pre-line">{e.text}</p>
          <div className="nums mt-4 flex flex-wrap gap-x-5 gap-y-1 text-sm text-soft"><span>Salvo em {date(e.saved_at)} às {hm(e.saved_at)}</span>{e.version > 1 && <button type="button" className="text-brand hover:underline" onClick={() => setVersions(e)}>Ver {e.version} versões</button>}{e.mine && <button type="button" className="text-brand hover:underline" onClick={() => setEdit(e)}>Corrigir</button>}</div>
        </li>))}</ol>
        : <Card><Empty title="Nenhum registro seu ainda" text="Registre a avaliação da demanda, os objetivos, a evolução e o encerramento do atendimento.">{d.can_write && <Button onClick={() => setModal("new")}>Novo registro</Button>}</Empty></Card>}
      {d.retention_until && d.retention_until <= me.clinic.today && <p className="mt-6 text-soft">O prazo de guarda terminou. <button type="button" className="font-medium text-bad underline" onClick={() => setModal("eliminate")}>Eliminar meus registros</button></p>}
      {(modal === "new" || edit) && <EntryModal id={id} today={me.clinic.today} entry={edit} onClose={() => { setModal(null); setEdit(null); }} />}
      {modal === "share" && <ShareModal id={id} own={me.professional_id!} onClose={() => setModal(null)} />}
      {modal === "eliminate" && <Eliminate id={id} onClose={() => setModal(null)} />}
      {versions && <Versions entry={versions} onClose={() => setVersions(null)} />}
    </>}</Query>
  );
}

function Unlock() {
  const [password, setPassword] = useState("");
  const open = useAction(() => api.post("/records/unlock", { password }));
  return (
    <form className="mx-auto mt-10 max-w-sm rounded-xl border border-line bg-paper p-6" onSubmit={(e) => { e.preventDefault(); open.mutate(); }}>
      <LockKeyhole className="mb-3 size-6 text-brand" /><h1 className="text-xl">Confirme sua senha</h1><p className="mt-1 mb-5 text-soft">O prontuário fica aberto por 15 minutos e cada acesso é registrado.</p>
      <Field label="Senha"><PasswordInput autoFocus autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
      <Button type="submit" className="mt-4 w-full" busy={open.isPending} disabled={!password}>Abrir prontuário</Button>
    </form>
  );
}

function EntryModal({ id, today, entry, onClose }: { id: string; today: string; entry: any; onClose: () => void }) {
  const [f, setF] = useState({ kind: "evolution", occurred_on: today, text: entry?.text ?? "", restricted: false });
  const [locked, setLocked] = useState(false), [password, setPassword] = useState("");
  const save = useAction(async () => {
    if (locked) await api.post("/records/unlock", { password });
    return entry ? api.post(`/records/entries/${entry.id}/revisions`, { text: f.text }) : api.post(`/records/${id}`, f);
  }, { done: "Registro salvo.", onDone: onClose, onError: (e) => { if (e.code === "records_locked") { setLocked(true); return true; } } });
  const close = () => { if (f.text === (entry?.text ?? "") || window.confirm("Descartar o texto que não foi salvo?")) onClose(); };
  return (
    <Modal wide title={entry ? "Corrigir registro" : "Novo registro"} onClose={close} footer={<><Button variant="secondary" onClick={close}>Voltar</Button><Button busy={save.isPending} disabled={!f.text.trim()} onClick={() => save.mutate()}>Salvar registro</Button></>}>
      <div className="space-y-4">
        {locked && <Notice tone="warn"><p className="mb-2">O tempo de acesso terminou. Confirme a senha para salvar; seu texto continua aqui.</p><Field label="Senha"><PasswordInput value={password} onChange={(e) => setPassword(e.target.value)} /></Field></Notice>}
        {entry ? <p className="text-soft">A versão atual continua guardada no histórico.</p> : <div className="grid gap-4 sm:grid-cols-2"><Field label="Tipo"><Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{Object.entries(RECORD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field><Field label="Data do atendimento"><Input type="date" max={today} value={f.occurred_on} onChange={(e) => setF({ ...f, occurred_on: e.target.value })} /></Field></div>}
        <Field label="Registro"><Textarea rows={14} className="leading-relaxed" value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} /></Field>
        {!entry && <Check checked={f.restricted} onChange={(restricted) => setF({ ...f, restricted })}>Material restrito ao psicólogo, como testes e protocolos. Não entra na cópia entregue ao paciente.</Check>}
      </div>
    </Modal>
  );
}

function Versions({ entry, onClose }: { entry: any; onClose: () => void }) {
  const q = useApi<any[]>(`/records/entries/${entry.id}/versions`);
  return <Modal wide title="Versões do registro" onClose={onClose}><Query q={q}>{(d) => <ol className="space-y-5">{d.map((v) => <li key={v.version}><p className="nums mb-1 font-medium">Versão {v.version}, {date(v.saved_at)} às {hm(v.saved_at)}</p><p className="leading-relaxed whitespace-pre-line">{v.text}</p></li>)}</ol>}</Query></Modal>;
}

function ShareModal({ id, own, onClose }: { id: string; own: string; onClose: () => void }) {
  const { data: profs } = useProfessionals(), grants = useApi<any[]>(`/records/${id}/grants`);
  const [f, setF] = useState({ grantee_id: "", reason: "", days: 30 as number | null });
  const save = useAction(() => api.post(`/records/${id}/grants`, f), { done: "Leitura autorizada.", onDone: () => setF({ grantee_id: "", reason: "", days: 30 }) });
  const revoke = useAction((g: string) => api.del(`/records/${id}/grants/${g}`), { done: "Autorização retirada." });
  const others = profs?.filter((p) => p.active && p.id !== own) ?? [];
  return (
    <Modal title="Autorizar colega" onClose={onClose} footer={others.length > 0 && <Button busy={save.isPending} disabled={!f.grantee_id || f.reason.trim().length < 5} onClick={() => save.mutate()}>Autorizar leitura</Button>}>
      {!!grants.data?.length && <ul className="mb-5 divide-y divide-line rounded-lg border border-line">{grants.data.map((g) => <li key={g.id} className="flex items-center justify-between gap-3 px-4 py-2.5"><span>{g.name}<span className="block text-sm text-soft">{g.reason}. {g.expires_at ? `Até ${date(g.expires_at)}` : "Sem prazo"}</span></span><button type="button" className="font-medium text-bad hover:underline" onClick={() => revoke.mutate(g.id)}>Retirar</button></li>)}</ul>}
      {others.length ? <div className="space-y-4">
        <p className="text-soft">O colega poderá ler os registros que você escreveu sobre este paciente, inclusive o material restrito. Ele não pode alterar nada.</p>
        <Field label="Profissional"><Select value={f.grantee_id} onChange={(e) => setF({ ...f, grantee_id: e.target.value })}><option value="">Escolha</option>{others.map((p) => <option key={p.id} value={p.id}>{p.name}, CRP {p.crp}</option>)}</Select></Field>
        <Field label="Motivo" hint="Fica registrado na auditoria."><Input value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field>
        <Field label="Prazo"><Select value={f.days ?? ""} onChange={(e) => setF({ ...f, days: e.target.value ? Number(e.target.value) : null })}><option value="7">7 dias</option><option value="30">30 dias</option><option value="180">6 meses</option><option value="">Sem prazo</option></Select></Field>
      </div> : <p className="text-soft">Não há outro profissional ativo na clínica.</p>}
    </Modal>
  );
}

function Eliminate({ id, onClose }: { id: string; onClose: () => void }) {
  const [password, setPassword] = useState("");
  const go = useAction(() => api.post(`/records/${id}/eliminate`, { password }), { done: "Registros eliminados.", onDone: onClose });
  return <Modal title="Eliminar registros" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button variant="danger" busy={go.isPending} disabled={!password} onClick={() => go.mutate()}>Eliminar de vez</Button></>}><p className="mb-4">Todos os registros que você escreveu sobre este paciente serão apagados e não poderão ser recuperados pelo sistema.</p><Field label="Senha"><PasswordInput value={password} onChange={(e) => setPassword(e.target.value)} /></Field></Modal>;
}

"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { Feature } from "@/components/shell";
import { Badge, Button, Card, Check, Empty, Field, Input, Notice, PageHead, Query, Segmented, Select, Switch, Table, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { hm, dayMonth } from "@/lib/format";
import { useAction, useApi, useMe } from "@/lib/hooks";

const INFO: Record<string, [string, string]> = {
  before_long: ["Lembrete antecipado", "Avisa com antecedência, por exemplo 24 horas antes."],
  before_short: ["Lembrete próximo da sessão", "Avisa pouco antes, por exemplo 2 horas antes."],
  same_day: ["Lembrete no dia da sessão", "Vai para todos os pacientes do dia, em um horário fixo."],
  payment: ["Lembrete de pagamento", "Só para sessões marcadas como realizadas e ainda não pagas."],
};
const SAMPLE: Record<string, string> = { "Nome do paciente": "Maria", Quando: "amanhã", Horário: "14:00", Data: "12/05/2027", Modalidade: "Online", Profissional: "Ana Souza", Consultório: "Seu consultório", Valor: "R$ 150,00", Link: "https://sala.exemplo" };
const LEADS = [30, 60, 120, 180, 240, 720, 1440, 2880, 4320];
const lead = (m: number) => (m < 60 ? `${m} minutos` : m < 2880 ? `${m / 60} ${m === 60 ? "hora" : "horas"}` : `${m / 1440} dias`);
const STATE: Record<string, ["good" | "warn" | "bad" | "brand" | "plain", string]> = { queued: ["warn", "Na fila"], sending: ["warn", "Enviando"], sent: ["brand", "Enviado"], delivered: ["good", "Entregue"], read: ["good", "Lido"], failed: ["bad", "Falhou"], skipped: ["plain", "Não enviado"] };

export default function Page() {
  const [tab, setTab] = useState<"rules" | "log">("rules");
  return (
    <>
      <PageHead title="Lembretes" text="As mensagens saem sozinhas, e só para pacientes que autorizaram o canal no cadastro ou no portal." />
      <Feature name="reminders" title="Lembretes automáticos fazem parte do plano Profissional" text="Avise cada paciente antes da sessão e reduza faltas, por WhatsApp e e-mail.">
        <div className="mb-5"><Segmented label="Seções" value={tab} onChange={setTab} options={[["rules", "Mensagens"], ["log", "Enviados"]]} /></div>
        {tab === "rules" ? <Rules /> : <Log />}
      </Feature>
    </>
  );
}

function Rules() {
  const q = useApi("/reminders/rules"), { data: me } = useMe();
  return <Query q={q}>{(d) => <div className="space-y-5">
    {!d.whatsapp_ready && !d.email_ready ? <Notice tone="warn">Nenhum canal está pronto para enviar. Conecte o WhatsApp em <Link className="font-medium underline" href="/configuracoes/integracoes">Integrações</Link>. O e-mail é ativado por quem administra o servidor.</Notice>
      : !d.whatsapp_ready ? <Notice>O e-mail está ativo. Para enviar também por WhatsApp, conecte sua conta em <Link className="font-medium underline" href="/configuracoes/integracoes">Integrações</Link>.</Notice> : null}
    {d.rules.map((r: any) => <Rule key={r.kind} rule={r} info={d} editable={me?.role === "admin"} />)}
  </div>}</Query>;
}

function Rule({ rule, info, editable }: { rule: any; info: any; editable: boolean }) {
  const [f, setF] = useState(rule), box = useRef<HTMLTextAreaElement>(null);
  const [title, text] = INFO[rule.kind];
  const changed = JSON.stringify(f) !== JSON.stringify({ ...rule, whatsapp_status: f.whatsapp_status });
  const save = useAction((body: any) => api.put(`/reminders/rules/${rule.kind}`, body), { done: "Lembrete salvo.", onDone: (r) => setF(r) });
  const submit = useAction(() => api.post(`/reminders/rules/${rule.kind}/whatsapp-template`), { done: "Modelo enviado para a Meta.", onDone: (r) => setF(r) });
  const set = (v: object) => setF({ ...f, ...v });
  const channel = (c: string, on: boolean) => set({ channels: on ? [...f.channels, c] : f.channels.filter((x: string) => x !== c) });
  const insert = (name: string) => {
    const el = box.current!, tag = `[${name}]`, at = el.selectionStart;
    set({ template: f.template.slice(0, at) + tag + f.template.slice(el.selectionEnd) });
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(at + tag.length, at + tag.length); });
  };
  const wa = rule.whatsapp_status;
  return (
    <Card>
      <div className="flex items-start justify-between gap-4 pt-1"><div><h2 className="text-lg">{title}</h2><p className="text-soft">{text}</p></div><Switch label={title} checked={f.enabled} disabled={!editable || save.isPending} onChange={(enabled) => { const next = { ...f, enabled }; setF(next); save.mutate(next); }} /></div>
      <details className="mt-4" open={rule.enabled}>
        <summary className="font-medium text-brand">Horário, canais e texto</summary>
        <fieldset disabled={!editable} className="mt-4 grid gap-x-8 gap-y-5 lg:grid-cols-2">
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              {f.minutes_before != null && <Field label="Antecedência"><Select value={f.minutes_before} onChange={(e) => set({ minutes_before: Number(e.target.value) })}>{[...new Set([...LEADS, f.minutes_before])].sort((a, b) => a - b).map((m) => <option key={m} value={m}>{lead(m)} antes</option>)}</Select></Field>}
              {f.send_time != null && <Field label="Horário de envio"><Input type="time" value={f.send_time} onChange={(e) => set({ send_time: e.target.value })} /></Field>}
              {f.days_after != null && <><Field label="Primeiro aviso, dias após a sessão"><Input type="number" min={0} max={60} value={f.days_after} onChange={(e) => set({ days_after: Number(e.target.value) })} /></Field><Field label="Repetir a cada (dias)"><Input type="number" min={1} max={60} value={f.repeat_days} onChange={(e) => set({ repeat_days: Number(e.target.value) })} /></Field><Field label="Máximo de avisos"><Input type="number" min={1} max={10} value={f.max_sends} onChange={(e) => set({ max_sends: Number(e.target.value) })} /></Field></>}
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-2"><Check checked={f.channels.includes("whatsapp")} onChange={(on) => channel("whatsapp", on)}>WhatsApp</Check><Check checked={f.channels.includes("email")} onChange={(on) => channel("email", on)}>E-mail</Check></div>
            <div>
              <label htmlFor={`t-${rule.kind}`} className="mb-1.5 block text-sm font-medium">Mensagem</label>
              <Textarea id={`t-${rule.kind}`} ref={box} rows={9} value={f.template} onChange={(e) => set({ template: e.target.value })} />
              {editable && <div className="mt-2 flex flex-wrap gap-1.5">{info.variables.map((v: string) => <button key={v} type="button" onClick={() => insert(v)} className="rounded-md bg-mist px-2 py-1 text-sm hover:bg-brand-pale">{v}</button>)}</div>}
            </div>
          </div>
          <div>
            <p className="mb-1.5 text-sm font-medium">Como o paciente recebe</p>
            <div className="rounded-xl rounded-tl-sm bg-brand-pale px-4 py-3 whitespace-pre-line">{f.template.replace(/\[([^\[\]]+)\]/g, (m: string, k: string) => (k === "Quando" && ["before_short", "same_day"].includes(rule.kind) ? "hoje" : SAMPLE[k] ?? m))}</div>
            {f.channels.includes("whatsapp") && <div className="mt-4 rounded-lg border border-line px-4 py-3">
              <p className="flex flex-wrap items-center gap-2 font-medium">Modelo no WhatsApp <Badge tone={wa === "APPROVED" ? "good" : wa === "REJECTED" ? "bad" : wa ? "warn" : "plain"}>{wa === "APPROVED" ? "Aprovado" : wa === "REJECTED" ? "Recusado" : wa ? "Em análise" : "Não enviado"}</Badge></p>
              <p className="mt-1 text-soft">A Meta precisa aprovar o texto antes do primeiro envio, e de novo a cada mudança.</p>
              {editable && wa !== "APPROVED" && <Button variant="secondary" className="mt-3" disabled={changed || !info.whatsapp_ready} busy={submit.isPending} onClick={() => submit.mutate()}>{wa ? "Atualizar situação" : "Enviar para aprovação"}</Button>}
              {changed && <p className="mt-2 text-sm text-warn">Salve o texto antes de enviar para aprovação.</p>}
            </div>}
          </div>
        </fieldset>
        {editable && <div className="mt-5 flex gap-2"><Button disabled={!changed} busy={save.isPending} onClick={() => save.mutate(f)}>Salvar lembrete</Button>{changed && <Button variant="ghost" onClick={() => setF(rule)}>Desfazer</Button>}</div>}
      </details>
    </Card>
  );
}

function Log() {
  const [status, setStatus] = useState("");
  const q = useApi<any[]>("/reminders/messages", { status }, { poll: 30_000 });
  return (
    <Card flush title="Últimos 100 lembretes" action={<Select aria-label="Situação" className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Todas as situações</option>{Object.entries(STATE).map(([k, [, v]]) => <option key={k} value={k}>{v}</option>)}</Select>}>
      <Query q={q}>{(d) => d.length ? <Table head={["Quando", "Paciente", "Lembrete", "Canal", "Situação"]}>{d.map((m) => <tr key={m.id}><td>{dayMonth(m.at)}, {hm(m.at)}</td><td><Link className="font-medium hover:underline" href={`/pacientes/${m.patient.id}`}>{m.patient.name}</Link></td><td className="text-soft">{INFO[m.kind][0]}</td><td className="text-soft">{m.channel === "whatsapp" ? "WhatsApp" : "E-mail"}</td><td><Badge tone={STATE[m.status][0]}>{STATE[m.status][1]}</Badge>{m.error && <span className="mt-1 block max-w-80 text-sm whitespace-normal text-soft">{m.error}</span>}</td></tr>)}</Table> : <Empty title="Nenhum lembrete ainda" text="Os envios aparecem aqui assim que a primeira mensagem entrar na fila." />}</Query>
    </Card>
  );
}

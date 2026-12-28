"use client";
import { CalendarPlus, FileLock2, Pencil } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { PatientModal } from "@/components/patient-form";
import { BookModal, PaymentModal, SessionModal } from "@/components/session";
import { Badge, Button, Card, Confirm, Empty, Figure, Input, LinkButton, Loading, Modal, PageHead, PaymentBadge, Query, Segmented, SessionBadge, Switch, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { FREQUENCY, METHOD, MODALITY, brl, capital, cpf, date, hm, moment, percent, phone, shortDay } from "@/lib/format";
import { has, useAction, useApi, useMe, type Appt, type Pay } from "@/lib/hooks";

type Tab = "summary" | "sessions" | "payments" | "canceled" | "privacy";
const SOURCE: Record<string, string> = { staff: "registrado pela equipe", portal: "pelo portal", whatsapp: "resposta no WhatsApp" };
const KIND: Record<string, string> = { data: "Tratamento de dados", whatsapp: "Lembretes por WhatsApp", email: "Lembretes por e-mail" };

export default function Page() {
  const { id } = useParams<{ id: string }>(), { data: me } = useMe(), router = useRouter();
  const p = useApi(`/patients/${id}`), o = useApi(`/patients/${id}/overview`);
  const [tab, setTab] = useState<Tab>("summary");
  const [modal, setModal] = useState<"edit" | "book" | "status" | "delete" | null>(null), [session, setSession] = useState<string | null>(null), [pay, setPay] = useState<Pay | null>(null), [invite, setInvite] = useState<string | null>(null);
  const status = useAction((s: string) => api.post(`/patients/${id}/status`, { status: s }), { done: "Situação atualizada.", onDone: () => setModal(null) });
  const remove = useAction(() => api.del(`/patients/${id}`), { done: "Paciente excluído.", onDone: () => router.replace("/pacientes") });
  const portal = useAction(() => api.post(`/patients/${id}/portal-invite`), { done: (r) => (r.email_sent ? "Convite enviado por e-mail." : undefined), onDone: (r) => setInvite(r.link) });
  const revoke = useAction(() => api.del(`/patients/${id}/portal`), { done: "Acesso ao portal removido." });
  if (!me) return <Loading />;
  return (
    <Query q={p}>{(d) => <>
      <PageHead title={d.full_name} text={<>{d.professional.name}, {FREQUENCY[d.frequency].toLowerCase()}, {brl(d.price_cents)} por sessão {d.status === "inactive" && <Badge>Inativo</Badge>}</>}>
        {me.professional_id === d.professional.id && <LinkButton variant="secondary" href={`/prontuarios/${id}`}><FileLock2 className="size-4.5" />Prontuário</LinkButton>}
        <Button variant="secondary" onClick={() => setModal("edit")}><Pencil className="size-4" />Editar</Button>
        <Button disabled={d.status !== "active"} onClick={() => setModal("book")}><CalendarPlus className="size-4.5" />Agendar</Button>
      </PageHead>
      <div className="mb-5"><Segmented label="Seções" value={tab} onChange={setTab} options={[["summary", "Resumo"], ["sessions", "Sessões"], ["payments", "Pagamentos"], ["canceled", "Cancelamentos"], ["privacy", "Privacidade e portal"]]} /></div>
      <Query q={o}>{(v) => {
        const canceled = v.appointments.filter((a: Appt) => a.status === "canceled"), done = v.appointments.filter((a: Appt) => a.status !== "canceled");
        if (tab === "summary") return (
          <div className="grid gap-5 lg:grid-cols-3">
            <Card title="Situação financeira"><dl className="grid grid-cols-2 gap-x-4 gap-y-5"><Figure label="Já pago" value={brl(v.finance.paid_cents)} /><Figure label="Em atraso" value={brl(v.finance.overdue_cents)} tone={v.finance.overdue_cents ? "bad" : undefined} /><Figure label="Pendente até hoje" value={brl(v.finance.due_cents)} /><Figure label="Sessões futuras" value={brl(v.finance.future_cents)} /></dl></Card>
            <Card title="Presença"><dl className="grid grid-cols-2 gap-x-4 gap-y-5"><Figure label="Realizadas" value={v.sessions.completed} /><Figure label="Faltas" value={v.sessions.no_show} /><Figure label="Canceladas" value={v.sessions.canceled} /><Figure label="Comparecimento" value={percent(v.sessions.attendance_rate)} /></dl></Card>
            <Card title="Próximas consultas" flush className="lg:row-span-2">{v.upcoming.length ? <ul className="divide-y divide-line">{v.upcoming.map((a: Appt) => <li key={a.id}><button type="button" className="nums flex w-full justify-between px-5 py-3 text-left hover:bg-mist" onClick={() => setSession(a.id)}><span>{capital(shortDay(a.starts_at))}, {hm(a.starts_at)}</span><span className="text-soft">{MODALITY[a.modality]}</span></button></li>)}</ul> : <Empty title="Nenhuma sessão marcada" />}</Card>
            <Card title="Cadastro" className="lg:col-span-2">
              <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
                {([["CPF", cpf(d.cpf)], ["Nascimento", d.birth_date && date(d.birth_date)], ["WhatsApp", phone(d.whatsapp)], ["Telefone", phone(d.phone)], ["E-mail", d.email], ["Cadastrado em", moment(d.created_at)], ["Endereço", [d.address.street, d.address.number, d.address.complement, d.address.district, d.address.city, d.address.state, d.address.zip].filter(Boolean).join(", ")], ["Observações administrativas", d.admin_notes]] as const).map(([k, x]) => <div key={k} className="min-w-0"><dt className="text-sm text-soft">{k}</dt><dd className="nums break-words whitespace-pre-line">{x || <span className="text-soft">Não informado</span>}</dd></div>)}
              </dl>
            </Card>
          </div>
        );
        if (tab === "sessions" || tab === "canceled") {
          const list = tab === "sessions" ? done : canceled;
          return <div className="space-y-5">
            <Card flush>{list.length ? <Table head={tab === "sessions" ? ["Data", "Modalidade", "Profissional", "Situação", "Pagamento"] : ["Sessão", "Cancelada em", "Quem pediu", "Motivo"]}>
              {list.map((a: Appt) => <tr key={a.id} className="cursor-pointer hover:bg-mist" onClick={() => setSession(a.id)}>
                <td><button type="button" className="font-medium">{date(a.starts_at)}, {hm(a.starts_at)}</button></td>
                {tab === "sessions" ? <><td className="text-soft">{MODALITY[a.modality]}</td><td className="text-soft">{a.professional.name}</td><td><SessionBadge status={a.status} /></td><td>{brl(a.payment.amount_cents)}</td></>
                  : <><td>{a.canceled_at && date(a.canceled_at)}</td><td className="text-soft">{a.canceled_by === "patient" ? "Paciente" : "Consultório"}</td><td className="max-w-72 truncate text-soft">{a.cancel_reason || "Não informado"}</td></>}
              </tr>)}</Table> : <Empty title={tab === "sessions" ? "Nenhuma sessão ainda" : "Nenhum cancelamento"} />}</Card>
            {tab === "canceled" && v.reschedules.length > 0 && <Card title="Reagendamentos"><ul className="nums space-y-1.5">{v.reschedules.map((r: any, i: number) => <li key={i}>De {moment(r.before)} para {moment(r.after)}</li>)}</ul></Card>}
          </div>;
        }
        if (tab === "payments") return <Card flush>{v.payments.length ? <Table head={["Sessão", "Valor", "Situação", "Forma", "Pago em", ""]}>{v.payments.map((x: Pay) => <tr key={x.id}><td>{date(x.session_at)}</td><td>{brl(x.amount_cents)}</td><td><PaymentBadge status={x.status} /></td><td className="text-soft">{x.method ? METHOD[x.method] : ""}</td><td className="text-soft">{x.paid_on && date(x.paid_on)}</td><td className="text-right"><button type="button" className="font-medium text-brand hover:underline" onClick={() => setPay(x)}>{x.status === "pending" || x.status === "overdue" ? "Registrar" : "Editar"}</button></td></tr>)}</Table> : <Empty title="Nenhum pagamento ainda" text="Cada sessão agendada cria um registro aqui." />}</Card>;
        return <Privacy d={d} me={me} onInvite={() => portal.mutate()} onRevoke={() => revoke.mutate()} busy={portal.isPending} onModal={setModal} />;
      }}</Query>
      {modal === "edit" && <PatientModal patient={d} onClose={() => setModal(null)} />}
      {modal === "book" && <BookModal patient={d} onClose={() => setModal(null)} />}
      {modal === "status" && <Confirm title={d.status === "active" ? "Inativar paciente" : "Reativar paciente"} action={d.status === "active" ? "Inativar" : "Reativar"} busy={status.isPending} onClose={() => setModal(null)} onConfirm={() => status.mutate(d.status === "active" ? "inactive" : "active")} text={d.status === "active" ? "O histórico continua guardado. O paciente deixa de receber lembretes e de contar no limite do plano." : "O paciente volta a aparecer nos agendamentos."} />}
      {modal === "delete" && <Confirm danger title="Excluir paciente" action="Excluir de vez" busy={remove.isPending} onClose={() => setModal(null)} onConfirm={() => remove.mutate()} text="O cadastro e os agendamentos são apagados e não podem ser recuperados. Pacientes com atendimentos registrados não podem ser excluídos durante o prazo de guarda." />}
      {session && <SessionModal id={session} onClose={() => setSession(null)} />}
      {pay && <PaymentModal payment={pay} onClose={() => setPay(null)} />}
      {invite && <Modal title="Envie o convite ao paciente" onClose={() => setInvite(null)}><p className="mb-3">O envio de e-mail não está configurado ou falhou. Copie este link e mande direto para o paciente. Ele vale por 7 dias e só pode ser usado uma vez.</p><Input readOnly value={invite} onFocus={(e) => e.target.select()} /><Button className="mt-3" onClick={() => navigator.clipboard.writeText(invite)}>Copiar link</Button></Modal>}
    </>}</Query>
  );
}

function Privacy({ d, me, onInvite, onRevoke, busy, onModal }: any) {
  const history = useApi<any[]>(`/patients/${d.id}/consents`);
  const consent = useAction((v: object) => api.post(`/patients/${d.id}/consents`, v), { done: "Autorização registrada." });
  const notify = useAction((enabled: boolean) => api.post(`/patients/${d.id}/notifications`, { enabled }), { done: "Preferência salva." });
  const download = useAction(() => api.download(`/patients/${d.id}/export`, `dados-${d.full_name.split(" ")[0].toLowerCase()}.json`));
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card title="Autorizações">
        <ul className="divide-y divide-line">
          {(["data", "whatsapp", "email"] as const).map((k) => <li key={k} className="flex items-center justify-between gap-4 py-3"><span>{KIND[k]}</span><Switch label={KIND[k]} checked={d.consents[k]} disabled={consent.isPending} onChange={(granted) => consent.mutate({ kind: k, granted })} /></li>)}
          <li className="flex items-center justify-between gap-4 py-3"><span>Lembretes ligados<span className="block text-sm text-soft">Pausa todos os canais sem apagar as autorizações.</span></span><Switch label="Lembretes ligados" checked={d.notifications_enabled} onChange={(v) => notify.mutate(v)} /></li>
        </ul>
        {!!history.data?.length && <details className="mt-3"><summary className="text-soft">Histórico de autorizações</summary><ul className="nums mt-2 space-y-1 text-soft">{history.data.map((c) => <li key={c.id}>{moment(c.at)}: {KIND[c.kind]} {c.granted ? "autorizado" : "retirado"}, {SOURCE[c.source]}</li>)}</ul></details>}
      </Card>
      <Card title="Portal do paciente">
        {!has(me, "portal") ? <p className="text-soft">O portal faz parte dos planos Profissional e Clínica.</p> : !d.portal ? <><p className="mb-4">O paciente vê as próprias sessões e pagamentos e pede mudanças de horário.</p><Button busy={busy} onClick={onInvite}>Convidar para o portal</Button></>
          : <><p className="mb-4">{d.portal.active ? `Acesso ativo com ${d.portal.email}.` : `Convite enviado para ${d.portal.email}, ainda não aceito.`}</p><div className="flex flex-wrap gap-2">{!d.portal.active && <Button busy={busy} onClick={onInvite}>Reenviar convite</Button>}<Button variant="secondary" onClick={onRevoke}>Remover acesso</Button></div></>}
      </Card>
      <Card title="Dados pessoais" className="lg:col-span-2">
        <div className="flex flex-wrap gap-2"><Button variant="secondary" busy={download.isPending} onClick={() => download.mutate()}>Baixar dados do paciente</Button><Button variant="secondary" onClick={() => onModal("status")}>{d.status === "active" ? "Inativar paciente" : "Reativar paciente"}</Button>{me.role === "admin" && <Button variant="ghost" className="!text-bad" onClick={() => onModal("delete")}>Excluir paciente</Button>}</div>
        <p className="mt-3 max-w-[70ch] text-soft">O arquivo atende ao pedido de acesso e portabilidade da LGPD. O prontuário é entregue à parte, pelo profissional responsável.</p>
      </Card>
    </div>
  );
}

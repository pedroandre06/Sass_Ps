"use client";
import { useState } from "react";
import { Button, Card, Empty, Query, Select, Table } from "@/components/ui";
import { date, hm } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const ACTIONS: Record<string, string> = {
  login: "Entrou no sistema", "login.locked": "Conta bloqueada por tentativas", "account.created": "Criou a conta", "password.changed": "Trocou a senha", "password.reset": "Redefiniu a senha", "password.invite": "Ativou o acesso", "2fa.enabled": "Ativou a verificação em duas etapas", "2fa.disabled": "Desativou a verificação em duas etapas", "sessions.revoked": "Desconectou outros dispositivos",
  "patient.created": "Cadastrou paciente", "patient.viewed": "Abriu cadastro de paciente", "patient.updated": "Editou paciente", "patient.active": "Reativou paciente", "patient.inactive": "Inativou paciente", "patient.exported": "Baixou dados do paciente", "patient.deleted": "Excluiu paciente", "patient.notifications": "Mudou lembretes do paciente", "consent.recorded": "Registrou autorização", "portal.invited": "Convidou para o portal", "portal.revoked": "Removeu acesso ao portal", "portal.profile_updated": "Paciente atualizou cadastro", "portal.cancel_requested": "Paciente pediu cancelamento", "portal.reschedule_requested": "Paciente pediu reagendamento",
  "appointment.created": "Agendou sessão", "appointment.updated": "Editou sessão", "appointment.rescheduled": "Reagendou sessão", "appointment.canceled": "Cancelou sessão", "appointment.status": "Marcou presença ou falta", "request.approved": "Aceitou pedido do paciente", "request.rejected": "Recusou pedido do paciente",
  "payment.updated": "Alterou pagamento", "payment.link_created": "Gerou link de pagamento", "payment.confirmed": "Pagamento confirmado pelo provedor", "report.exported": "Exportou relatório",
  "record.unlocked": "Destrancou prontuários", "record.unlock_failed": "Errou a senha do prontuário", "record.viewed": "Leu prontuário", "record.denied": "Tentou abrir prontuário sem permissão", "record.created": "Criou registro no prontuário", "record.revised": "Corrigiu registro no prontuário", "record.versions_viewed": "Viu versões do prontuário", "record.shared": "Autorizou colega no prontuário", "record.unshared": "Retirou autorização no prontuário", "record.exported": "Baixou cópia do prontuário", "record.eliminated": "Eliminou registros do prontuário",
  "clinic.updated": "Mudou configurações", "team.invited": "Convidou pessoa", "team.updated": "Editou pessoa da equipe", "professional.hours": "Mudou horários", "reminder.updated": "Mudou lembrete", "integration.saved": "Salvou integração", "integration.removed": "Removeu integração", "google.connected": "Conectou Google Calendar", "google.disconnected": "Desconectou Google Calendar", "subscription.checkout": "Iniciou assinatura", "subscription.plan_changed": "Mudou de plano", "subscription.canceled": "Cancelou renovação", "subscription.synced": "Assinatura atualizada pelo provedor",
};
export default function Page() {
  const [action, setAction] = useState(""), [pages, setPages] = useState<number[]>([]);
  const q = useApi<any[]>("/audit", { action, before: pages.at(-1) });
  return (
    <Card flush title="Registro de atividades" action={<Select aria-label="Tipo de atividade" className="!w-auto" value={action} onChange={(e) => { setAction(e.target.value); setPages([]); }}><option value="">Todas</option><option value="record.">Prontuários</option><option value="patient.">Pacientes</option><option value="appointment.">Agenda</option><option value="payment.">Pagamentos</option><option value="login">Acessos</option><option value="team.">Equipe</option></Select>}>
      <Query q={q}>{(d) => d.length ? <><Table head={["Quando", "Quem", "O que fez", "IP"]}>{d.map((r) => <tr key={r.id}><td>{date(r.at)}, {hm(r.at)}</td><td>{r.user ?? "Sistema"}</td><td>{ACTIONS[r.action] ?? r.action}</td><td className="text-soft">{r.ip}</td></tr>)}</Table>
        <div className="flex justify-end gap-2 border-t border-line px-5 py-3"><Button variant="secondary" disabled={!pages.length} onClick={() => setPages(pages.slice(0, -1))}>Mais recentes</Button><Button variant="secondary" disabled={d.length < 50} onClick={() => setPages([...pages, d.at(-1).id])}>Mais antigas</Button></div></> : <Empty title="Nenhuma atividade neste filtro" />}</Query>
    </Card>
  );
}

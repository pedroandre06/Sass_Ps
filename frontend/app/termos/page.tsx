import { Legal } from "@/components/legal";
export const metadata = { title: "Termos de uso" };
export default () => <Legal title="Termos de uso" sections={[
  ["O serviço", "A plataforma oferece agenda, financeiro, lembretes, portal e prontuário para profissionais de psicologia. Ela apoia a gestão do consultório e não substitui o julgamento profissional."],
  ["Responsabilidade do profissional", "O profissional responde pela regularidade do seu registro no CRP, pelo conteúdo do prontuário e por obter as autorizações dos pacientes."],
  ["Conta e acesso", "Cada pessoa usa seu próprio acesso. Compartilhar senhas prejudica o sigilo e o registro de quem acessou cada prontuário."],
  ["Teste, assinatura e cancelamento", "O teste é gratuito e não pede cartão. A assinatura renova todo mês e pode ser cancelada a qualquer momento, valendo até o fim do período pago."],
  ["Quando a assinatura vence", "Depois da tolerância de 5 dias, a conta passa a permitir apenas consulta e exportação dos dados."],
  ["Encerramento", "Antes de encerrar a conta, exporte os dados que precisa guardar. A guarda do prontuário pelo prazo legal continua sendo obrigação do profissional ou da clínica."],
]} />;

import { Legal } from "@/components/legal";
export const metadata = { title: "Política de privacidade" };
export default () => <Legal title="Política de privacidade" sections={[
  ["Quem decide sobre os dados", "A clínica ou o profissional é o controlador dos dados dos pacientes. A plataforma é operadora: trata esses dados só para prestar o serviço contratado. Para os dados de cadastro e cobrança dos assinantes, a plataforma é a controladora."],
  ["Quais dados são tratados", "Cadastro de profissionais e pacientes, agenda, pagamentos, autorizações e registros de acesso. O prontuário contém dados de saúde, que são sensíveis, e fica acessível apenas ao profissional que o escreveu e a quem ele autorizar."],
  ["Como protegemos", "CPF, endereço, observações e prontuários são cifrados. Os dados de cada clínica ficam isolados das demais, os acessos aos prontuários são registrados e as senhas nunca são guardadas em texto legível."],
  ["Mensagens", "Lembretes por WhatsApp e e-mail só são enviados com autorização do paciente, que pode retirá-la no portal, com a clínica ou respondendo SAIR no WhatsApp."],
  ["Por quanto tempo guardamos", "Prontuários são mantidos pelo prazo definido pela clínica, de no mínimo 5 anos, conforme a Resolução CFP 001/2009. O texto dos lembretes é apagado após 180 dias."],
  ["Com quem compartilhamos", "Somente com os serviços que a clínica conectar, como WhatsApp, Mercado Pago, Stripe e Google Calendar, e no limite do necessário para cada um."],
  ["Direitos do titular", "O paciente pode confirmar o tratamento, acessar, corrigir e baixar seus dados pelo portal ou pedindo à clínica. Contato do encarregado: preencha aqui o nome e o e-mail."],
]} />;

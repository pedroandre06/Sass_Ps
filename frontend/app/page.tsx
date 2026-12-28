import Link from "next/link";
import { DayLine } from "@/components/day-line";
import { Logo } from "@/components/logo";
import { PlanCards } from "@/components/plan-cards";
import { LinkButton } from "@/components/ui";

const day = (time: string, name: string, status: "completed" | "scheduled", color = 0, modality: "in_person" | "online" = "in_person") => ({ id: time + name, starts_at: `2027-01-12T${time}:00-03:00`, duration: 50, modality, status, patient: { id: "", name }, professional: { id: "", name: "", color } });
const EXAMPLE = [day("08:00", "Marina", "completed"), day("09:00", "Otávio", "completed"), day("10:00", "Lívia", "scheduled"), day("13:00", "Caio", "scheduled"), day("14:00", "Helena", "scheduled"), day("16:00", "Rui", "scheduled")];
const FEATURES = [
  ["Agenda que não deixa marcar em cima", "Dia, semana e mês, com sessões recorrentes. Dois pacientes nunca ficam no mesmo horário do mesmo profissional."],
  ["Lembretes com autorização", "WhatsApp e e-mail saem sozinhos, com o seu texto, só para quem aceitou receber. O paciente pode parar quando quiser."],
  ["Financeiro ligado à sessão", "Cada sessão gera uma cobrança. Você vê o que entrou, o que está em aberto e quem está em atraso."],
  ["Portal do paciente", "O paciente confere horários, abre a sala online, paga e pede mudanças sem trocar mensagens."],
];
export default function Page() {
  return (
    <div className="bg-paper">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5"><Logo /><nav className="flex items-center gap-1 sm:gap-3"><a href="#planos" className="hidden px-3 py-2 font-medium sm:block">Planos</a><Link href="/entrar" className="px-3 py-2 font-medium">Entrar</Link><LinkButton href="/criar-conta" >Criar conta</LinkButton></nav></header>
      <main>
        <section className="mx-auto max-w-6xl px-5 pt-12 pb-14 sm:pt-20">
          <h1 className="max-w-[17ch] text-[clamp(2.4rem,6.5vw,4.4rem)] leading-[1.04] tracking-[-0.035em]">O consultório em ordem, a cabeça na sessão.</h1>
          <p className="mt-5 max-w-[52ch] text-lg text-soft">Agenda, lembretes, pagamentos e prontuário protegido para psicólogas, psicólogos e clínicas de psicologia.</p>
          <div className="mt-7 flex flex-wrap gap-3"><LinkButton href="/criar-conta" className="min-h-12 px-6">Testar grátis, sem cartão</LinkButton><LinkButton href="#planos" variant="ghost" className="min-h-12">Ver planos</LinkButton></div>
          <figure className="m-0 mt-12 rounded-2xl border border-line bg-paper px-5 py-4 shadow-[0_24px_60px_-32px_rgb(23_48_59/0.35)] sm:px-7"><DayLine sessions={EXAMPLE} now="2027-01-12T10:22:00-03:00" /><figcaption className="mt-3 text-sm text-soft">A linha do dia mostra sessões, intervalos e a hora atual. Nomes de exemplo.</figcaption></figure>
        </section>
        <section className="bg-mist"><div className="mx-auto grid max-w-6xl gap-x-14 gap-y-10 px-5 py-16 sm:grid-cols-2">{FEATURES.map(([t, d]) => <div key={t}><h2 className="text-xl">{t}</h2><p className="mt-2 max-w-[52ch] text-soft">{d}</p></div>)}</div></section>
        <section className="bg-ink text-white"><div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 lg:grid-cols-[1.1fr_1fr]"><h2 className="max-w-[18ch] text-[clamp(1.8rem,4vw,2.7rem)] tracking-[-0.025em]">O prontuário é de quem atende. Nem a administração da clínica abre.</h2><ul className="space-y-4 text-white/85"><li>Cada registro é cifrado com uma chave própria da clínica.</li><li>Só o autor lê o que escreveu, e só ele pode autorizar um colega.</li><li>Abrir pede a senha de novo, e cada leitura fica registrada.</li><li>Correções criam uma nova versão. O texto anterior continua guardado.</li></ul></div></section>
        <section id="planos" className="mx-auto max-w-6xl px-5 py-16"><h2 className="mb-7 text-3xl">Planos</h2><PlanCards /></section>
      </main>
      <footer className="border-t border-line"><div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-4 px-5 py-8 text-soft"><span>Alento</span><span className="flex flex-wrap gap-x-5 gap-y-2"><Link href="/portal/entrar">Portal do paciente</Link><Link href="/termos">Termos de uso</Link><Link href="/privacidade">Privacidade</Link></span></div></footer>
    </div>
  );
}

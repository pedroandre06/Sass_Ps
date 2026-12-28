export type Plan = { code: string; name: string; description: string; price_cents: number; max_professionals: number | null; max_patients: number | null; features: string[] };
export const FEATURES: Record<string, string> = { reminders: "Lembretes automáticos", reports: "Relatórios em PDF e Excel", portal: "Portal do paciente", online_payments: "Cobrança online", google_calendar: "Google Calendar", team: "Equipe, recepção e agenda compartilhada" };
export const planItems = (p: Plan) => [
  p.max_professionals ? `${p.max_professionals} ${p.max_professionals === 1 ? "psicólogo" : "psicólogos"}` : "Vários profissionais",
  p.max_patients ? `Até ${p.max_patients} pacientes ativos` : "Pacientes ilimitados", "Agenda, financeiro e prontuário protegido",
  ...Object.keys(FEATURES).filter((f) => p.features.includes(f)).map((f) => FEATURES[f]),
];

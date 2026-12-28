import type { Metadata } from "next";
import { AuthPage, LoginForm } from "@/components/auth";
export const metadata: Metadata = { title: "Portal do paciente" };
export default () => <AuthPage title="Portal do paciente" text="Veja suas sessões e pagamentos." footer="O acesso é criado pelo consultório. Se você não recebeu o convite, fale com seu psicólogo ou com a recepção."><LoginForm portal /></AuthPage>;

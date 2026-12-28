import type { Metadata } from "next";
import Link from "next/link";
import { AuthPage, LoginForm } from "@/components/auth";
export const metadata: Metadata = { title: "Entrar" };
export default () => <AuthPage title="Entrar no consultório" footer={<><p>Ainda não tem conta? <Link href="/criar-conta" className="font-medium text-brand hover:underline">Criar conta</Link></p><Link href="/portal/entrar" className="mt-4 block rounded-2xl border border-brand-pale bg-mist p-3.5 hover:bg-brand-pale"><span className="block text-xs">É paciente?</span><span className="block text-sm font-semibold text-brand">Abrir o portal do paciente →</span></Link></>}><LoginForm /></AuthPage>;

"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthPage, useForm } from "@/components/auth";
import { Button, Check, Field, Input, Notice, PasswordInput, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { brl } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Plan } from "@/lib/plans";

export default function Page() {
  const router = useRouter(), { error, busy, run } = useForm(), plans = useApi<Plan[]>("/plans");
  const [f, setF] = useState({ clinic_name: "", name: "", email: "", password: "", crp: "", plan: "profissional", accept_terms: false }), [practices, setPractices] = useState(true);
  const set = (v: Partial<typeof f>) => setF((s) => ({ ...s, ...v })), e = error?.fields ?? {};
  useEffect(() => { const plan = new URLSearchParams(window.location.search).get("plano"); if (plan) set({ plan }); }, []);
  return (
    <AuthPage title="Crie seu consultório" text="Teste sem cartão. Seus dados continuam seus se você decidir não assinar." footer={<>Já tem conta? <Link href="/entrar" className="font-medium text-brand hover:underline">Entrar</Link></>}>
      <form className="space-y-4" onSubmit={(ev) => { ev.preventDefault(); run(async () => { await api.post("/auth/signup", { ...f, crp: practices ? f.crp : null }); router.replace("/painel"); }); }}>
        {error && <Notice tone="bad">{error.message}</Notice>}
        <Field label="Seu nome completo" error={e.name}><Input required minLength={3} autoComplete="name" value={f.name} onChange={(x) => set({ name: x.target.value })} /></Field>
        <Field label="Nome do consultório ou clínica" error={e.clinic_name}><Input required minLength={2} autoComplete="organization" value={f.clinic_name} onChange={(x) => set({ clinic_name: x.target.value })} /></Field>
        <Check checked={practices} onChange={setPractices}>Eu atendo pacientes</Check>
        {practices && <Field label="CRP" error={e.crp}><Input required placeholder="05/12345" value={f.crp} onChange={(x) => set({ crp: x.target.value })} /></Field>}
        <Field label="E-mail" error={e.email}><Input required type="email" autoComplete="email" value={f.email} onChange={(x) => set({ email: x.target.value })} /></Field>
        <Field label="Senha" hint="Pelo menos 10 caracteres, com letras e números."><PasswordInput required minLength={10} autoComplete="new-password" value={f.password} onChange={(x) => set({ password: x.target.value })} /></Field>
        <Field label="Plano para testar" hint="Você pode trocar depois."><Select value={f.plan} onChange={(x) => set({ plan: x.target.value })}>{plans.data?.map((p) => <option key={p.code} value={p.code}>{p.name}, {brl(p.price_cents)} por mês após o teste</option>) ?? <option value={f.plan}>Carregando</option>}</Select></Field>
        <Check checked={f.accept_terms} onChange={(accept_terms) => set({ accept_terms })}>Li e aceito os <Link href="/termos" target="_blank" className="text-brand underline">termos de uso</Link> e a <Link href="/privacidade" target="_blank" className="text-brand underline">política de privacidade</Link></Check>
        <Button type="submit" busy={busy} disabled={!f.accept_terms} className="w-full">Criar conta e começar o teste</Button>
      </form>
    </AuthPage>
  );
}

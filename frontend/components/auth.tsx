"use client";
import { useQueryClient } from "@tanstack/react-query";
import { CalendarDays, HeartHandshake, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { Logo } from "./logo";
import { Button, Field, Input, Notice, PasswordInput } from "./ui";

const FEATURES = [
  { icon: CalendarDays, title: "Agenda integrada", text: "Lembretes automáticos e gestão de horários" },
  { icon: ShieldCheck, title: "Prontuário protegido", text: "Conteúdo criptografado e acesso com registro" },
  { icon: HeartHandshake, title: "Portal do paciente", text: "Sessões e pagamentos em um só lugar" },
];

export const AuthPage = ({ title, text, children, footer }: { title: string; text?: string; children: React.ReactNode; footer?: React.ReactNode }) => (
  <div className="auth flex min-h-dvh flex-col font-sans lg:flex-row">
    <aside className="relative flex flex-col justify-between gap-8 overflow-hidden bg-linear-to-br from-[#165265] via-[#103e4d] to-[#0d313e] p-8 text-white sm:p-12 lg:w-[47%] lg:p-16">
      <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="auth-blob absolute -top-24 -left-24 size-[30rem] rounded-[42%_58%_63%_37%/45%_40%_60%_55%] bg-[#97c2cc]/15" />
        <div className="absolute -right-24 -bottom-32 size-[32rem] rounded-[60%_40%_35%_65%/55%_60%_40%_45%] bg-[#609fb0]/15" />
      </div>
      <Link href="/" className="relative self-start"><Logo /></Link>
      <div className="relative max-w-md">
        <p className="font-display text-3xl leading-[1.15] font-bold tracking-tight sm:text-4xl">Cuidar de quem cuida da mente.</p>
        <p className="mt-4 text-base leading-relaxed text-[#e6f0f2]/90">Simplifique a rotina do seu consultório com uma plataforma feita para psicólogos. Mais tempo para a escuta, menos tempo com burocracia.</p>
      </div>
      <ul className="relative hidden gap-4 border-t border-white/10 pt-6 sm:grid">
        {FEATURES.map(({ icon: Icon, title, text }) => (
          <li key={title} className="flex items-center gap-3.5">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-white/10 bg-white/10"><Icon className="size-4 text-[#c5dde2]" aria-hidden /></span>
            <span><span className="block text-sm leading-tight font-semibold">{title}</span><span className="mt-0.5 block text-xs text-[#c5dde2]/80">{text}</span></span>
          </li>
        ))}
      </ul>
    </aside>
    <main className="flex flex-1 flex-col items-center justify-center p-6 sm:p-10">
      <div className="auth-card w-full max-w-[440px] rounded-3xl border border-brand-pale bg-paper p-7 shadow-[0_20px_50px_-12px_rgb(16_62_77/0.08)] sm:p-10">
        <h1 className="text-2xl font-bold">{title}</h1>
        {text && <p className="mt-1.5 text-soft">{text}</p>}
        <div className="mt-6">{children}</div>
        {footer && <div className="mt-6 border-t border-line pt-5 text-soft">{footer}</div>}
      </div>
      <footer className="mt-8 flex gap-3 text-xs text-soft">
        <span>© {new Date().getFullYear()} Alento</span>
        <Link href="/privacidade" className="hover:text-brand">Privacidade</Link>
        <Link href="/termos" className="hover:text-brand">Termos</Link>
      </footer>
    </main>
  </div>
);

/** Estado de um formulário sem sessão ativa. */
export function useForm() {
  const [error, setError] = useState<ApiError | null>(null), [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError(null);
    try { await fn(); } catch (e) { setError(e instanceof ApiError ? e : new ApiError(0, "error", "Algo deu errado. Tente de novo.")); } finally { setBusy(false); }
  };
  return { error, busy, run };
}

export function LoginForm({ portal = false }: { portal?: boolean }) {
  const router = useRouter(), client = useQueryClient(), { error, busy, run } = useForm();
  const [f, setF] = useState({ email: "", password: "", code: "" });
  const [back, setBack] = useState<string | null>(null);
  useEffect(() => { const v = new URLSearchParams(window.location.search).get("volta"); if (v && /^\/[a-z]/.test(v)) setBack(v); }, []);
  const needsCode = error?.code === "code_required" || error?.code === "invalid_code" || !!f.code;
  const go = (clinic_id?: string) => run(async () => {
    const r = await api.post("/auth/login", { ...f, code: f.code || null, portal, clinic_id });
    client.clear();
    router.replace(r.role === "platform" ? "/plataforma" : portal ? "/portal" : back ?? "/painel");
  });
  if (error?.code === "choose_clinic") return <div className="space-y-2"><p className="mb-3">Você tem acesso em mais de um consultório. Qual quer abrir?</p>{error.data.clinics.map((c: any) => <Button key={c.id} variant="secondary" className="w-full" busy={busy} onClick={() => go(c.id)}>{c.name}</Button>)}</div>;
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); go(); }}>
      {error && <Notice tone={error.code === "code_required" ? "brand" : "bad"}>{error.message}</Notice>}
      <Field label="E-mail"><Input type="email" autoComplete="username" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
      <Field label="Senha"><PasswordInput autoComplete="current-password" required value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
      {needsCode && <Field label="Código de 6 dígitos"><Input autoFocus inputMode="numeric" autoComplete="one-time-code" maxLength={6} className="nums !w-36" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} /></Field>}
      <Button type="submit" busy={busy} className="w-full">Entrar</Button>
      <p><Link href={`/esqueci-senha${portal ? "?portal=1" : ""}`} className="font-medium text-brand hover:underline">Esqueci minha senha</Link></p>
    </form>
  );
}

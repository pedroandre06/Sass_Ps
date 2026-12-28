"use client";
import { useState } from "react";
import { AuthPage, useForm } from "@/components/auth";
import { Button, Field, Input, Notice } from "@/components/ui";
import { api } from "@/lib/api";
export default function Page() {
  const [email, setEmail] = useState(""), [sent, setSent] = useState<boolean | null>(null), { error, busy, run } = useForm();
  return (
    <AuthPage title="Recuperar senha" text="Enviaremos um link para criar uma nova senha.">
      {sent !== null ? <Notice tone={sent ? "good" : "warn"}>{sent ? "Se houver uma conta com este e-mail, o link chega em alguns minutos. Ele vale por 1 hora." : "O envio de e-mail ainda não está configurado nesta instalação. Fale com o suporte."}</Notice>
        : <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { const portal = new URLSearchParams(window.location.search).has("portal"); setSent((await api.post("/auth/forgot", { email, portal })).email_configured); }); }}>{error && <Notice tone="bad">{error.message}</Notice>}<Field label="E-mail"><Input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field><Button type="submit" busy={busy} className="w-full">Enviar link</Button></form>}
    </AuthPage>
  );
}

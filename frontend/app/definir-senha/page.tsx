"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthPage, useForm } from "@/components/auth";
import { useToast } from "@/components/toast";
import { Button, Field, Notice, PasswordInput } from "@/components/ui";
import { api } from "@/lib/api";
export default function Page() {
  const router = useRouter(), toast = useToast(), { error, busy, run } = useForm();
  const [token, setToken] = useState(""), [password, setPassword] = useState("");
  // O token vem depois do "#": assim não vai para logs nem para outros sites.
  useEffect(() => { setToken(window.location.hash.slice(1)); window.history.replaceState(null, "", window.location.pathname); }, []);
  return (
    <AuthPage title="Defina sua senha" text="Use pelo menos 10 caracteres, com letras e números.">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { const r = await api.post("/auth/reset", { token, password }); toast("Senha definida. Entre para continuar."); router.replace(r.portal ? "/portal/entrar" : "/entrar"); }); }}>
        {error && <Notice tone="bad">{error.message}</Notice>}
        <Field label="Nova senha"><PasswordInput required minLength={10} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" busy={busy} className="w-full">Definir senha</Button>
      </form>
    </AuthPage>
  );
}

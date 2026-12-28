"use client";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { api } from "@/lib/api";
import { moment } from "@/lib/format";
import { useAction, useApi, useMe } from "@/lib/hooks";
import { Badge, Button, Card, Field, Input, Modal, PasswordInput, Query } from "./ui";

const device = (ua: string | null) => {
  if (!ua) return "Dispositivo desconhecido";
  const os = /iPhone|iPad/.test(ua) ? "iPhone ou iPad" : /Android/.test(ua) ? "Android" : /Windows/.test(ua) ? "Windows" : /Mac/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "outro sistema";
  const app = /Edg/.test(ua) ? "Edge" : /Firefox/.test(ua) ? "Firefox" : /Chrome/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : "Navegador";
  return `${app} em ${os}`;
};

export function Security({ twoFactor = true }: { twoFactor?: boolean }) {
  const { data: me } = useMe(), sessions = useApi<any[]>("/auth/sessions");
  const [p, setP] = useState({ current_password: "", new_password: "" }), [modal, setModal] = useState(false);
  const change = useAction(() => api.post("/auth/password", p), { done: "Senha alterada. Os outros dispositivos foram desconectados.", onDone: () => setP({ current_password: "", new_password: "" }) });
  const others = useAction(() => api.post("/auth/sessions/revoke-others"), { done: "Outros dispositivos desconectados." });
  return (
    <div className="max-w-3xl space-y-5">
      {twoFactor && me && <Card title="Verificação em duas etapas" action={<Badge tone={me.totp_enabled ? "good" : "warn"}>{me.totp_enabled ? "Ativa" : "Desativada"}</Badge>}><p className="mb-4 max-w-[65ch] text-soft">Além da senha, pede um código do seu celular ao entrar. Recomendada para quem acessa prontuários.</p><Button variant={me.totp_enabled ? "secondary" : "primary"} onClick={() => setModal(true)}>{me.totp_enabled ? "Desativar" : "Ativar"}</Button></Card>}
      <Card title="Trocar senha"><form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}><Field label="Senha atual"><PasswordInput autoComplete="current-password" value={p.current_password} onChange={(e) => setP({ ...p, current_password: e.target.value })} /></Field><Field label="Nova senha" hint="Pelo menos 10 caracteres, com letras e números."><PasswordInput autoComplete="new-password" value={p.new_password} onChange={(e) => setP({ ...p, new_password: e.target.value })} /></Field><div className="sm:col-span-2"><Button type="submit" busy={change.isPending} disabled={!p.current_password || !p.new_password}>Trocar senha</Button></div></form></Card>
      <Card title="Dispositivos conectados"><Query q={sessions}>{(d) => <><ul className="divide-y divide-line">{d.map((s) => <li key={s.id} className="nums flex items-center justify-between gap-3 py-2.5"><span>{device(s.user_agent)}<span className="block text-sm text-soft">Entrou em {moment(s.created_at)}, IP {s.ip}</span></span>{s.current && <Badge tone="good">Este dispositivo</Badge>}</li>)}</ul>{d.length > 1 && <Button variant="secondary" className="mt-3" busy={others.isPending} onClick={() => others.mutate()}>Desconectar os outros</Button>}</>}</Query></Card>
      {modal && me && <TwoFactor on={me.totp_enabled} onClose={() => setModal(false)} />}
    </div>
  );
}

function TwoFactor({ on, onClose }: { on: boolean; onClose: () => void }) {
  const [password, setPassword] = useState(""), [code, setCode] = useState(""), [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const start = useAction(() => api.post("/auth/2fa/setup", { password }), { onDone: setSetup });
  const finish = useAction(() => api.post(`/auth/2fa/${on ? "disable" : "enable"}`, { password, code }), { done: on ? "Verificação desativada." : "Verificação ativada.", onDone: onClose });
  const needCode = on || !!setup;
  return (
    <Modal title={on ? "Desativar verificação em duas etapas" : "Ativar verificação em duas etapas"} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); (needCode ? finish : start).mutate(); }}>
        {!setup && <Field label="Sua senha"><PasswordInput autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>}
        {setup && <><p>Abra o Google Authenticator, Authy ou outro aplicativo de códigos e leia a imagem.</p><div className="grid place-items-center rounded-lg border border-line p-4"><QRCodeSVG value={setup.uri} size={176} /></div><p className="text-sm text-soft">Sem câmera? Digite esta chave: <code className="break-all">{setup.secret}</code></p></>}
        {needCode && <Field label="Código de 6 dígitos"><Input inputMode="numeric" autoComplete="one-time-code" maxLength={6} className="nums !w-36" value={code} onChange={(e) => setCode(e.target.value)} /></Field>}
        <Button type="submit" busy={start.isPending || finish.isPending} disabled={!password || (needCode && code.length !== 6)}>{on ? "Desativar" : setup ? "Ativar" : "Continuar"}</Button>
      </form>
    </Modal>
  );
}

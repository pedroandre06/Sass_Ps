"use client";
import { useState } from "react";
import { Badge, Button, Card, Field, Input, Query } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";

const INFO: Record<string, { name: string; text: string; feature: string; fields: Record<string, string> }> = {
  whatsapp: { name: "WhatsApp Business", text: "Envia lembretes pelo número oficial do consultório. Os dados estão no painel Meta for Developers, no produto WhatsApp do seu aplicativo.", feature: "reminders", fields: { phone_number_id: "ID do número de telefone", waba_id: "ID da conta do WhatsApp Business", access_token: "Token de acesso permanente", app_secret: "Chave secreta do aplicativo", verify_token: "Token de verificação (crie uma senha qualquer e repita na Meta)" } },
  mercadopago: { name: "Mercado Pago", text: "Recebe por PIX e cartão direto na sua conta. Os dados estão em Suas integrações, no site do Mercado Pago para desenvolvedores.", feature: "online_payments", fields: { access_token: "Access token de produção", webhook_secret: "Assinatura secreta do webhook" } },
  stripe: { name: "Stripe", text: "Recebe por cartão direto na sua conta Stripe.", feature: "online_payments", fields: { secret_key: "Chave secreta", webhook_secret: "Segredo de assinatura do webhook" } },
};
export default function Page() {
  const q = useApi("/integrations");
  return <Query q={q}>{(d) => <div className="max-w-3xl space-y-5">{Object.keys(INFO).map((k) => <Integration key={k} id={k} data={d.providers[k]} />)}<p className="text-soft">E-mail: {d.email_ready ? "ativo nesta instalação." : "ainda não configurado por quem administra o servidor."} As credenciais ficam cifradas e não voltam para a tela depois de salvas.</p></div>}</Query>;
}
function Integration({ id, data }: { id: string; data: any }) {
  const info = INFO[id];
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries<any>(data.fields).map(([k, v]) => [k, v.value ?? ""])));
  const save = useAction(() => api.put(`/integrations/${id}`, values), { done: "Integração salva.", onDone: () => setValues((v) => Object.fromEntries(Object.entries(v).map(([k, x]) => [k, data.fields[k].secret ? "" : x]))) });
  const remove = useAction(() => api.del(`/integrations/${id}`), { done: "Integração removida." });
  const any = Object.values<any>(data.fields).some((f) => f.filled);
  return (
    <Card title={info.name} action={<Badge tone={data.ready ? "good" : any ? "warn" : "plain"}>{data.ready ? "Conectado" : any ? "Faltam dados" : "Não configurado"}</Badge>}>
      <p className="max-w-[65ch] text-soft">{info.text}</p>
      <details className="mt-3"><summary className="font-medium text-brand">{any ? "Alterar dados" : "Configurar"}</summary>
        <form className="mt-4 space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          {Object.entries(info.fields).map(([k, label]) => <Field key={k} label={label}><Input type={data.fields[k].secret ? "password" : "text"} autoComplete="off" placeholder={data.fields[k].secret && data.fields[k].filled ? "Já salvo. Preencha só para trocar" : ""} value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })} /></Field>)}
          <Field label="Endereço do webhook" hint="Cadastre este endereço no painel do provedor para receber as confirmações."><Input readOnly value={data.webhook_url} onFocus={(e) => e.target.select()} /></Field>
          <div className="flex gap-2"><Button type="submit" busy={save.isPending}>Salvar {info.name}</Button>{any && <Button variant="ghost" className="!text-bad" busy={remove.isPending} onClick={() => remove.mutate()}>Remover</Button>}</div>
        </form>
      </details>
    </Card>
  );
}

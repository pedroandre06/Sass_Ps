"use client";
import { useState } from "react";
import { Button, Card, Field, Input, PhoneInput, Query, Switch } from "@/components/ui";
import { api } from "@/lib/api";
import { cpf, date } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
export default function Page() { const q = useApi("/portal/profile"); return <Query q={q}>{(d) => <Profile d={d} />}</Query>; }
function Profile({ d }: { d: any }) {
  const [f, setF] = useState({ phone: d.phone ?? "", whatsapp: d.whatsapp ?? "", address: d.address }), [errors, setErrors] = useState<Record<string, string>>({});
  const save = useAction(() => api.put("/portal/profile", f), { done: "Dados salvos.", onDone: () => setErrors({}), onError: (e) => setErrors(e.fields) });
  const consent = useAction((v: object) => api.post("/portal/consents", v), { done: "Preferência salva." });
  const download = useAction(() => api.download("/portal/export", "meus-dados.json"));
  const addr = (k: string, label: string, cls = "") => <Field label={label} className={cls}><Input value={f.address[k]} maxLength={k === "state" ? 2 : undefined} onChange={(e) => setF({ ...f, address: { ...f.address, [k]: e.target.value } })} /></Field>;
  return (
    <div className="space-y-5"><h1 className="text-xl">Meus dados</h1>
      <Card title="Cadastro"><dl className="mb-5 grid gap-3 sm:grid-cols-2">{[["Nome", d.full_name], ["E-mail", d.email], ["CPF", cpf(d.cpf)], ["Nascimento", d.birth_date && date(d.birth_date)]].map(([k, v]) => <div key={k}><dt className="text-sm text-soft">{k}</dt><dd className="nums break-words">{v || "Não informado"}</dd></div>)}</dl>
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}><Field label="WhatsApp" error={errors.whatsapp}><PhoneInput value={f.whatsapp} onChange={(whatsapp) => setF({ ...f, whatsapp })} /></Field><Field label="Telefone" error={errors.phone}><PhoneInput value={f.phone} onChange={(phone) => setF({ ...f, phone })} /></Field>{addr("street", "Rua")}{addr("number", "Número")}{addr("complement", "Complemento")}{addr("district", "Bairro")}{addr("city", "Cidade")}{addr("state", "UF")}{addr("zip", "CEP")}<div className="sm:col-span-2"><Button type="submit" busy={save.isPending}>Salvar dados</Button><p className="mt-2 text-soft">Para corrigir nome, CPF ou e-mail, fale com o consultório.</p></div></form></Card>
      <Card title="Lembretes que você aceita receber"><ul className="divide-y divide-line">{([["whatsapp", "Por WhatsApp"], ["email", "Por e-mail"]] as const).map(([k, label]) => <li key={k} className="flex items-center justify-between py-3"><span>{label}</span><Switch label={label} checked={d.consents[k]} disabled={consent.isPending} onChange={(granted) => consent.mutate({ kind: k, granted })} /></li>)}</ul></Card>
      <Card title="Seus direitos"><p className="mb-4 max-w-[65ch] text-soft">Você pode baixar seus dados de cadastro, sessões e autorizações. Para uma cópia do prontuário, peça ao profissional que atende você.</p><Button variant="secondary" busy={download.isPending} onClick={() => download.mutate()}>Baixar meus dados</Button></Card>
    </div>
  );
}

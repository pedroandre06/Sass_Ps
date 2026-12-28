"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, Card, Check, Field, HoursEditor, Input, MoneyInput, PhoneInput, Query, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { METHOD } from "@/lib/format";
import { useAction, useApi, useMe } from "@/lib/hooks";

const ZONES = ["America/Sao_Paulo", "America/Noronha", "America/Bahia", "America/Fortaleza", "America/Recife", "America/Belem", "America/Cuiaba", "America/Campo_Grande", "America/Manaus", "America/Porto_Velho", "America/Boa_Vista", "America/Rio_Branco"];
export default function Page() {
  const { data: me } = useMe(), router = useRouter();
  const admin = me?.role === "admin", q = useApi(admin ? "/clinic" : null);
  useEffect(() => { if (me && !admin) router.replace(me.professional_id ? "/configuracoes/minha-agenda" : "/configuracoes/seguranca"); }, [me, admin, router]);
  return admin ? <Query q={q}>{(d) => <Form initial={d} />}</Query> : null;
}
function Form({ initial }: { initial: any }) {
  const [f, setF] = useState(initial), [errors, setErrors] = useState<Record<string, string>>({});
  const set = (v: object) => setF({ ...f, ...v });
  const save = useAction(() => api.put("/clinic", f), { done: "Configurações salvas.", onDone: () => setErrors({}), onError: (e) => setErrors(e.fields) });
  const text = (key: string, label: string, extra: object = {}) => <Field label={label} error={errors[key]}><Input value={f[key] ?? ""} onChange={(e) => set({ [key]: e.target.value })} {...extra} /></Field>;
  return (
    <form className="max-w-3xl space-y-5" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <Card title="Dados do consultório"><div className="grid gap-4 sm:grid-cols-2">{text("name", "Nome")}{text("document", "CNPJ ou CPF")}{text("email", "E-mail de contato", { type: "email" })}<Field label="Telefone" error={errors.phone}><PhoneInput value={f.phone ?? ""} onChange={(phone) => set({ phone })} /></Field><Field label="Endereço" className="sm:col-span-2"><Textarea rows={2} value={f.address ?? ""} onChange={(e) => set({ address: e.target.value })} /></Field><Field label="Fuso horário"><Select value={f.timezone} onChange={(e) => set({ timezone: e.target.value })}>{[...new Set([...ZONES, f.timezone])].map((z) => <option key={z} value={z}>{z.split("/")[1].replaceAll("_", " ")}</option>)}</Select></Field></div></Card>
      <Card title="Padrão das sessões"><div className="grid gap-4 sm:grid-cols-2"><Field label="Duração padrão (minutos)" error={errors.default_duration}><Input type="number" min={10} max={480} value={f.default_duration} onChange={(e) => set({ default_duration: Number(e.target.value) })} /></Field><Field label="Valor padrão"><MoneyInput value={f.default_price_cents} onChange={(default_price_cents) => set({ default_price_cents })} /></Field></div><div className="mt-4"><Check checked={f.charge_no_show} onChange={(charge_no_show) => set({ charge_no_show })}>Cobrar sessões em que o paciente faltou</Check></div></Card>
      <Card title="Dias e horários de funcionamento"><HoursEditor value={f.working_hours} onChange={(working_hours) => set({ working_hours })} /></Card>
      <Card title="Formas de pagamento aceitas"><div className="flex flex-wrap gap-x-6 gap-y-3">{Object.entries(METHOD).map(([k, v]) => <Check key={k} checked={f.payment_methods.includes(k)} onChange={(on) => set({ payment_methods: on ? [...f.payment_methods, k] : f.payment_methods.filter((m: string) => m !== k) })}>{v}</Check>)}</div>{errors.payment_methods && <p className="mt-2 text-bad">Escolha pelo menos uma.</p>}</Card>
      <Card title="Guarda de prontuários"><Field label="Prazo de guarda (anos)" error={errors.retention_years && "O mínimo é de 5 anos."} hint="O CFP exige pelo menos 5 anos. Aumente se outra norma, contrato ou decisão judicial pedir."><Input type="number" min={5} max={50} className="!w-28" value={f.retention_years} onChange={(e) => set({ retention_years: Number(e.target.value) })} /></Field></Card>
      <Button type="submit" busy={save.isPending}>Salvar configurações</Button>
    </form>
  );
}

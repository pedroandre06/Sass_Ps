"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { FREQUENCY } from "@/lib/format";
import { useAction, useMe, useProfessionals } from "@/lib/hooks";
import { useToast } from "./toast";
import { Button, Check, CpfInput, Field, Input, Modal, MoneyInput, PhoneInput, Select, Textarea } from "./ui";

const ADDRESS = { zip: "", street: "", number: "", complement: "", district: "", city: "", state: "" };

export function PatientModal({ patient, onClose, onSaved }: { patient?: any; onClose: () => void; onSaved?: (id: string) => void }) {
  const { data: me } = useMe();
  const { data: profs } = useProfessionals();
  const toast = useToast();
  const [f, setF] = useState(() => ({
    full_name: patient?.full_name ?? "", cpf: patient?.cpf ?? "", birth_date: patient?.birth_date ?? "", phone: patient?.phone ?? "", whatsapp: patient?.whatsapp ?? "", email: patient?.email ?? "",
    professional_id: patient?.professional.id ?? me!.professional_id ?? "", price_cents: patient?.price_cents ?? me!.clinic.default_price_cents, frequency: patient?.frequency ?? "weekly", admin_notes: patient?.admin_notes ?? "",
    data_consent: false, whatsapp_consent: false, email_consent: false,
  }));
  const [address, setAddress] = useState({ ...ADDRESS, ...patient?.address });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = (v: Partial<typeof f>) => setF((s) => ({ ...s, ...v }));
  const save = useAction(() => {
    const body = { ...f, address, birth_date: f.birth_date || null, admin_notes: f.admin_notes || null, email_consent: f.email_consent && !!f.email, whatsapp_consent: f.whatsapp_consent && !!f.whatsapp };
    return patient ? api.put(`/patients/${patient.id}`, body) : api.post("/patients", body);
  }, {
    onDone: (r) => {
      toast(r.consent_reset?.length ? "Cadastro salvo. O contato mudou: registre de novo a autorização para lembretes." : patient ? "Cadastro salvo." : "Paciente cadastrado.");
      onClose();
      onSaved?.(r.id);
    },
    onError: (e) => setErrors(e.code === "cpf_taken" ? { cpf: e.message } : e.fields),
  });
  const cannotMove = me!.role === "psychologist" || (!!patient && me!.role !== "admin");
  const addr = (key: keyof typeof ADDRESS, label: string, className: string, extra: object = {}) => <Field label={label} className={className}><Input value={address[key]} onChange={(e) => setAddress({ ...address, [key]: e.target.value })} {...extra} /></Field>;
  return (
    <Modal wide title={patient ? "Editar cadastro" : "Cadastrar paciente"} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Voltar</Button><Button busy={save.isPending} onClick={() => save.mutate()}>{patient ? "Salvar" : "Cadastrar paciente"}</Button></>}>
      <div className="grid gap-4 sm:grid-cols-6">
        <Field label="Nome completo" className="sm:col-span-6" error={errors.full_name}><Input autoComplete="off" value={f.full_name} onChange={(e) => set({ full_name: e.target.value })} /></Field>
        <Field label="CPF" className="sm:col-span-3" error={errors.cpf}><CpfInput value={f.cpf} onChange={(cpf) => set({ cpf })} /></Field>
        <Field label="Data de nascimento" className="sm:col-span-3" error={errors.birth_date}><Input type="date" value={f.birth_date} onChange={(e) => set({ birth_date: e.target.value })} /></Field>
        <Field label="WhatsApp" className="sm:col-span-2" error={errors.whatsapp}><PhoneInput value={f.whatsapp} onChange={(whatsapp) => set({ whatsapp })} /></Field>
        <Field label="Telefone" className="sm:col-span-2" error={errors.phone}><PhoneInput value={f.phone} onChange={(phone) => set({ phone })} /></Field>
        <Field label="E-mail" className="sm:col-span-2" error={errors.email}><Input type="email" value={f.email} onChange={(e) => set({ email: e.target.value })} /></Field>
        <Field label="Profissional responsável" className="sm:col-span-6" error={errors.professional_id} hint={patient && me!.role === "admin" ? "Ao trocar, os registros anteriores do prontuário continuam restritos a quem os escreveu." : undefined}>
          <Select disabled={cannotMove} value={f.professional_id} onChange={(e) => set({ professional_id: e.target.value })}><option value="">Escolha</option>{profs?.filter((p) => p.active || p.id === f.professional_id).map((p) => <option key={p.id} value={p.id}>{p.name}, CRP {p.crp}</option>)}</Select>
        </Field>
        <Field label="Valor da sessão" className="sm:col-span-3"><MoneyInput value={f.price_cents} onChange={(price_cents) => set({ price_cents })} /></Field>
        <Field label="Frequência" className="sm:col-span-3"><Select value={f.frequency} onChange={(e) => set({ frequency: e.target.value })}>{Object.entries(FREQUENCY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <details className="sm:col-span-6" open={!!patient && Object.values(address).some(Boolean)}>
          <summary className="font-medium text-brand">Endereço</summary>
          <div className="mt-3 grid gap-4 sm:grid-cols-6">
            {addr("zip", "CEP", "sm:col-span-2", { inputMode: "numeric", maxLength: 9 })}{addr("street", "Rua", "sm:col-span-4")}{addr("number", "Número", "sm:col-span-2")}{addr("complement", "Complemento", "sm:col-span-2")}{addr("district", "Bairro", "sm:col-span-2")}{addr("city", "Cidade", "sm:col-span-4")}{addr("state", "UF", "sm:col-span-2", { maxLength: 2 })}
          </div>
        </details>
        <Field label="Observações administrativas" className="sm:col-span-6" hint="Visível para a recepção. Informações clínicas ficam no prontuário."><Textarea rows={2} value={f.admin_notes} onChange={(e) => set({ admin_notes: e.target.value })} /></Field>
        {!patient && (
          <fieldset className="space-y-2.5 sm:col-span-6"><legend className="mb-2 font-medium">Autorizações dadas pelo paciente</legend>
            <Check checked={f.data_consent} onChange={(data_consent) => set({ data_consent })}>Ciente de como os dados são tratados (termo assinado ou aceito)</Check>
            <Check checked={f.whatsapp_consent} disabled={!f.whatsapp} onChange={(whatsapp_consent) => set({ whatsapp_consent })}>Aceita receber lembretes por WhatsApp</Check>
            <Check checked={f.email_consent} disabled={!f.email} onChange={(email_consent) => set({ email_consent })}>Aceita receber lembretes por e-mail</Check>
          </fieldset>
        )}
      </div>
    </Modal>
  );
}

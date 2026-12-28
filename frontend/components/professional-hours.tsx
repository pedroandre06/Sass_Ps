"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { Button, Check, HoursEditor } from "./ui";

export function ProfessionalHours({ prof }: { prof: any }) {
  const [custom, setCustom] = useState<boolean>(prof.custom_hours), [hours, setHours] = useState(prof.working_hours);
  const save = useAction(() => api.put(`/professionals/${prof.id}/hours`, { working_hours: custom ? hours : null }), { done: "Horários salvos." });
  return <><Check checked={!custom} onChange={(v) => setCustom(!v)}>Usar o horário do consultório</Check>{custom && <div className="mt-3"><HoursEditor value={hours} onChange={setHours} /></div>}<Button className="mt-4" busy={save.isPending} onClick={() => save.mutate()}>Salvar horários</Button></>;
}

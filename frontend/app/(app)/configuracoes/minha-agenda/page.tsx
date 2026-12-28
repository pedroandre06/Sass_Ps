"use client";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { ProfessionalHours } from "@/components/professional-hours";
import { Button, Card, Notice, Query } from "@/components/ui";
import { api } from "@/lib/api";
import { has, useAction, useApi, useMe } from "@/lib/hooks";

export default function Page() { return <Suspense><Agenda /></Suspense>; }
function Agenda() {
  const { data: me } = useMe(), result = useSearchParams().get("google");
  const q = useApi(me?.professional_id ? `/professionals/${me.professional_id}` : null);
  const connect = useAction(() => api.post("/integrations/google/connect"), { onDone: (r) => window.location.assign(r.url) });
  const off = useAction(() => api.del("/integrations/google/connection"), { done: "Google Calendar desconectado." });
  return <Query q={q}>{(p) => <div className="max-w-3xl space-y-5">
    {result && <Notice tone={result === "ok" ? "good" : "bad"}>{result === "ok" ? "Google Calendar conectado. As próximas sessões aparecem lá em alguns minutos." : "Não foi possível conectar o Google Calendar. Tente de novo."}</Notice>}
    <Card title="Meus horários de atendimento"><ProfessionalHours prof={p} /></Card>
    <Card title="Google Calendar"><p className="mb-4 max-w-[65ch] text-soft">Copia suas sessões para o Google Calendar. O nome do paciente não é enviado: o evento aparece só como “Sessão”.</p>{!has(me, "google_calendar") ? <p>Disponível nos planos Profissional e Clínica.</p> : p.google_connected ? <Button variant="secondary" busy={off.isPending} onClick={() => off.mutate()}>Desconectar</Button> : <Button variant="secondary" busy={connect.isPending} onClick={() => connect.mutate()}>Conectar Google Calendar</Button>}</Card>
  </div>}</Query>;
}

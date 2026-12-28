"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useToast } from "@/components/toast";
import { api, ApiError } from "./api";

export type Me = {
  id: string; name: string; email: string; role: "admin" | "psychologist" | "receptionist" | "patient" | "platform";
  totp_enabled: boolean; professional_id: string | null;
  clinic: { id: string; name: string; timezone: string; default_duration: number; default_price_cents: number; payment_methods: string[]; today: string };
  plan: { code: string; name: string; features: string[]; state: "trial" | "active" | "grace" | "blocked"; ends_at: string | null };
};
export type Prof = { id: string; name: string; crp: string; specialty: string | null; color: number; active: boolean; working_hours: Hours };
export type Hours = Record<string, [string, string][]>;
export type Appt = {
  id: string; starts_at: string; ends_at: string; duration: number; modality: "in_person" | "online"; meeting_url: string | null;
  price_cents: number; status: "scheduled" | "completed" | "canceled" | "no_show"; series_id: string | null; notes: string | null;
  cancel_reason: string | null; canceled_by: string | null; canceled_at: string | null; patient: { id: string; name: string };
  professional: { id: string; name: string; color: number }; payment: { id: string; status: string; amount_cents: number };
};
export type Pay = {
  id: string; patient: { id: string; name: string }; professional: { id: string; name: string }; session_at: string; session_status: string;
  due_date: string; amount_cents: number; status: string; method: string | null; paid_on: string | null; notes: string | null; provider: string | null;
};

export function useApi<T = any>(path: string | null, params?: Record<string, unknown>, options: { poll?: number } = {}) {
  return useQuery<T, ApiError>({
    queryKey: [path, params ?? null],
    queryFn: () => api.get(path!, params),
    enabled: !!path,
    refetchInterval: options.poll,
    placeholderData: (previous, query) => (query?.queryKey[0] === path ? previous : undefined),
  });
}

export const useMe = () => useQuery<Me, ApiError>({ queryKey: ["/auth/me", null], queryFn: () => api.get("/auth/me"), staleTime: 60_000 });
export const useProfessionals = () => useApi<Prof[]>("/professionals");
export const has = (me: Me | undefined, feature: string) => !!me?.plan?.features.includes(feature);

/** Executa uma alteração, atualiza a tela e mostra o resultado. */
export function useAction<V = void>(fn: (v: V) => Promise<any>, options: { done?: string | ((r: any) => string | undefined); onDone?: (r: any, v: V) => void; onError?: (e: ApiError, v: V) => boolean | void } = {}) {
  const client = useQueryClient();
  const toast = useToast();
  return useMutation<any, ApiError, V>({
    mutationFn: fn,
    onSuccess: (result, vars) => {
      void client.invalidateQueries();
      const text = typeof options.done === "function" ? options.done(result) : options.done;
      if (text) toast(text);
      options.onDone?.(result, vars);
    },
    onError: (error, vars) => {
      if (!options.onError?.(error, vars)) toast(error.message, "bad");
    },
  });
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [state, setState] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setState(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return state;
}

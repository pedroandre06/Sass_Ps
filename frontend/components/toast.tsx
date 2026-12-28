"use client";
import { Check, CircleAlert } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

type Toast = { id: number; text: string; tone: "good" | "bad" };
const Context = createContext<(text: string, tone?: Toast["tone"]) => void>(() => {});
export const useToast = () => useContext(Context);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const push = useCallback((text: string, tone: Toast["tone"] = "good") => {
    const id = Date.now() + Math.random();
    setItems((list) => [...list.slice(-2), { id, text, tone }]);
    setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), tone === "bad" ? 7000 : 4000);
  }, []);
  // Como popover, o aviso aparece por cima dos modais.
  useEffect(() => {
    if (!box.current?.showPopover) return;
    box.current.hidePopover();
    if (items.length) box.current.showPopover();
  }, [items]);
  return (
    <Context.Provider value={push}>
      {children}
      <div ref={box} popover="manual" role="status" aria-live="polite" className="pointer-events-none fixed inset-auto top-4 left-1/2 m-0 w-[min(26rem,calc(100vw-2rem))] -translate-x-1/2 space-y-2 bg-transparent p-0">
        {items.map((t) => (
          <div key={t.id} className={`flex items-start gap-2.5 rounded-lg px-4 py-3 text-white shadow-lg ${t.tone === "bad" ? "bg-bad" : "bg-ink"}`}>
            {t.tone === "bad" ? <CircleAlert className="mt-0.5 size-4.5 shrink-0" /> : <Check className="mt-0.5 size-4.5 shrink-0" />}
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </Context.Provider>
  );
}

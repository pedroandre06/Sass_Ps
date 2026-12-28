"use client";
import { useQueryClient } from "@tanstack/react-query";
import { Bell, CalendarDays, ChartColumn, Eye, EyeOff, FileLock2, LayoutDashboard, LogOut, Menu, MessageCircle, Search, Settings, UserRound, Users, Wallet, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { date, moment, phone } from "@/lib/format";
import { has, useApi, useDebounced, useMe, type Me } from "@/lib/hooks";
import { Logo } from "./logo";
import { Avatar, Button, Empty, Loading, cx } from "./ui";

const NAV = [
  { href: "/painel", label: "Painel", icon: LayoutDashboard, show: () => true },
  { href: "/agenda", label: "Agenda", icon: CalendarDays, show: () => true },
  { href: "/pacientes", label: "Pacientes", icon: UserRound, show: () => true },
  { href: "/prontuarios", label: "Prontuários", icon: FileLock2, show: (m: Me) => !!m.professional_id && m.role !== "receptionist" },
  { href: "/financeiro", label: "Financeiro", icon: Wallet, show: () => true },
  { href: "/lembretes", label: "Lembretes", icon: MessageCircle, show: () => true },
  { href: "/relatorios", label: "Relatórios", icon: ChartColumn, show: (m: Me) => m.role !== "receptionist" },
  { href: "/equipe", label: "Equipe", icon: Users, show: (m: Me) => m.role === "admin" },
  { href: "/configuracoes", label: "Configurações", icon: Settings, show: () => true },
];

export function useLogout(to = "/entrar") {
  const client = useQueryClient(), router = useRouter();
  return async () => {
    await api.post("/auth/logout").catch(() => {});
    client.clear();
    router.replace(to);
  };
}

export function Shell({ children }: { children: React.ReactNode }) {
  const { data: me, error, refetch } = useMe();
  const router = useRouter(), path = usePathname();
  const [open, setOpen] = useState(false), [hidden, setHidden] = useState(false);
  const logout = useLogout();
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    if (error?.status === 401) router.replace(`/entrar?volta=${encodeURIComponent(path)}`);
    if (me?.role === "patient") router.replace("/portal");
    if (me?.role === "platform") router.replace("/plataforma");
  }, [error, me, router, path]);

  if (error && error.status !== 401) return <main className="grid min-h-dvh place-items-center"><Empty title={error.code === "suspended" ? "Conta suspensa" : "Não foi possível abrir"} text={error.message}><Button variant="secondary" onClick={() => refetch()}>Tentar de novo</Button><Button variant="ghost" onClick={logout}>Sair</Button></Empty></main>;
  if (!me || me.role === "patient" || me.role === "platform") return <main className="mx-auto max-w-3xl pt-24"><Loading /></main>;

  const nav = (
    <nav aria-label="Principal" className="flex-1 space-y-0.5 overflow-y-auto px-3">
      {NAV.filter((n) => n.show(me)).map(({ href, label, icon: Icon }) => {
        const on = path === href || path.startsWith(`${href}/`);
        return <Link key={href} href={href} aria-current={on ? "page" : undefined} className={cx("flex min-h-11 items-center gap-3 rounded-xl px-3.5 text-sm font-medium", on ? "bg-brand-pale font-semibold text-brand" : "text-soft hover:bg-mist hover:text-ink")}><Icon className="size-[1.15rem]" strokeWidth={1.9} />{label}</Link>;
      })}
    </nav>
  );
  const side = (
    <>
      <div className="mb-3 flex h-16 shrink-0 items-center border-b border-line px-5"><Link href="/painel"><Logo /></Link></div>
      {nav}
      <div className="flex items-center gap-3 border-t border-line p-4">
        <Avatar name={me.name} />
        <span className="min-w-0 flex-1 leading-tight"><b className="block truncate font-medium">{me.name}</b><span className="block truncate text-sm text-soft">{me.clinic.name}</span></span>
        <button type="button" onClick={logout} aria-label="Sair" className="grid size-9 place-items-center rounded-lg text-soft hover:bg-mist"><LogOut className="size-4.5" /></button>
      </div>
    </>
  );
  return (
    <div className={cx("app min-h-dvh lg:pl-64", hidden && path === "/painel" && "privacy")}>
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 flex-col border-r border-line bg-paper lg:flex">{side}</aside>
      {open && (
        <div className="fixed inset-0 z-40 bg-ink/40 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="flex h-full w-[min(17rem,85vw)] flex-col bg-paper" onClick={(e) => e.stopPropagation()}>{side}</aside>
        </div>
      )}
      <header className="sticky top-0 z-10 flex h-16 items-center gap-2 border-b border-line bg-paper/90 px-4 backdrop-blur-md sm:px-8">
        <button type="button" onClick={() => setOpen(true)} aria-label="Abrir menu" className="grid size-10 shrink-0 place-items-center rounded-lg hover:bg-paper lg:hidden"><Menu className="size-5" /></button>
        <PatientSearch />
        {path === "/painel" && (
          <button type="button" onClick={() => setHidden(!hidden)} aria-pressed={hidden} aria-label="Modo privacidade" title="Ocultar ou mostrar valores e nomes de pacientes no painel" className={cx("flex h-10 shrink-0 items-center gap-2 rounded-xl border border-line px-3 text-xs font-medium hover:bg-brand-pale", hidden ? "bg-brand-pale text-brand" : "text-soft")}>
            {hidden ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}<span className="hidden sm:inline">{hidden ? "Privado" : "Privacidade"}</span>
          </button>
        )}
        <Notifications />
      </header>
      <PlanBanner me={me} />
      <main className="mx-auto max-w-[78rem] px-4 pt-7 pb-16 sm:px-8">{children}</main>
    </div>
  );
}

function PlanBanner({ me }: { me: Me }) {
  const { state, ends_at } = me.plan;
  if (state === "active") return null;
  const left = ends_at ? Math.max(0, Math.ceil((Date.parse(ends_at) - Date.now()) / 86_400_000)) : 0;
  if (state === "trial" && left > 7) return null;
  const text = state === "trial" ? `Seu teste gratuito termina em ${left} ${left === 1 ? "dia" : "dias"}.`
    : state === "grace" ? `A assinatura venceu em ${date(ends_at!)}. Regularize para não perder o acesso à edição.`
    : "A assinatura venceu. Você pode consultar tudo, mas não editar.";
  return (
    <div className={cx("flex flex-wrap items-center gap-x-3 px-4 py-2.5 sm:px-8", state === "blocked" ? "bg-bad-pale text-bad" : "bg-warn-pale text-warn")}>
      {text}{me.role === "admin" && <Link href="/configuracoes/assinatura" className="font-medium underline">Ver planos</Link>}
    </div>
  );
}

function useOutside(close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const click = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) close(); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("pointerdown", click);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", click); document.removeEventListener("keydown", key); };
  });
  return ref;
}

function PatientSearch() {
  const [text, setText] = useState(""), [open, setOpen] = useState(false), [index, setIndex] = useState(0);
  const term = useDebounced(text.trim()), router = useRouter();
  const q = useApi(open && term.length > 1 ? "/patients" : null, { search: term, size: 6 });
  const ref = useOutside(() => setOpen(false));
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); input.current?.focus(); } };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, []);
  const items: any[] = q.data?.items ?? [];
  const go = (id: string) => { setOpen(false); setText(""); router.push(`/pacientes/${id}`); };
  return (
    <div ref={ref} className="relative min-w-0 flex-1">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4.5 -translate-y-1/2 text-soft" />
      <input ref={input} type="search" role="combobox" aria-label="Buscar paciente" aria-expanded={open && term.length > 1} aria-controls="busca-lista" placeholder="Buscar paciente por nome, telefone ou CPF" value={text}
        onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true); setIndex(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(i + 1, items.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(i - 1, 0)); }
          if (e.key === "Enter" && items[index]) go(items[index].id);
        }}
        className="h-10 w-full max-w-md rounded-xl border border-line bg-mist pr-3 pl-10 text-sm text-ellipsis placeholder:text-soft focus:border-line focus:bg-paper focus:outline-2 focus:outline-brand/25" />
      {open && term.length > 1 && (
        <ul id="busca-lista" role="listbox" className="absolute top-12 left-0 w-full max-w-md overflow-hidden rounded-xl border border-line bg-paper py-1 shadow-lg">
          {q.data && !items.length && <li className="px-4 py-3 text-soft">Nenhum paciente encontrado.</li>}
          {!q.data && <li className="px-4 py-3 text-soft">Buscando…</li>}
          {items.map((p, i) => (
            <li key={p.id} role="option" aria-selected={i === index}><button type="button" tabIndex={-1} onClick={() => go(p.id)} onPointerEnter={() => setIndex(i)} className={cx("flex w-full items-center gap-3 px-4 py-2 text-left", i === index && "bg-mist")}>
              <Avatar name={p.full_name} color={p.professional.color} /><span className="min-w-0"><b className="sensitive block truncate font-medium">{p.full_name}</b><span className="text-sm text-soft">{phone(p.whatsapp ?? p.phone) || p.professional.name}</span></span>
            </button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const q = useApi<any[]>("/notifications", undefined, { poll: 60_000 });
  const ref = useOutside(() => setOpen(false));
  const client = useQueryClient();
  const unread = q.data?.filter((n) => !n.read).length ?? 0;
  const toggle = async () => {
    if (open && unread) await api.post("/notifications/read").then(() => client.invalidateQueries({ queryKey: ["/notifications"] })).catch(() => {});
    setOpen(!open);
  };
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={toggle} aria-expanded={open} aria-label={unread ? `Avisos, ${unread} não lidos` : "Avisos"} className="relative grid size-10 place-items-center rounded-lg hover:bg-paper">
        <Bell className="size-5" strokeWidth={1.9} />{unread > 0 && <span className="nums absolute top-1 right-1 grid min-w-4.5 place-items-center rounded-full bg-bad px-1 text-xs font-semibold text-white">{unread}</span>}
      </button>
      {open && (
        <div className="absolute top-12 right-0 w-[min(23rem,calc(100vw-2rem))] overflow-hidden rounded-xl border border-line bg-paper shadow-lg">
          <div className="flex items-center justify-between border-b border-line px-4 py-2.5"><h2 className="text-base">Avisos</h2><button type="button" onClick={toggle} aria-label="Fechar avisos" className="grid size-8 place-items-center text-soft"><X className="size-4.5" /></button></div>
          <ul className="max-h-96 divide-y divide-line overflow-y-auto">
            {!q.data?.length && <li className="px-4 py-6 text-center text-soft">Nenhum aviso por enquanto.</li>}
            {q.data?.map((n) => (
              <li key={n.id}><Link href={n.link ?? "/painel"} onClick={() => { if (unread) api.post("/notifications/read").then(() => client.invalidateQueries({ queryKey: ["/notifications"] })).catch(() => {}); setOpen(false); }} className={cx("block px-4 py-3 hover:bg-mist", !n.read && "bg-brand-pale/50")}>
                <b className="block font-medium">{n.title}</b>{n.body && <span className="sensitive block text-soft">{n.body}</span>}<span className="nums text-sm text-soft">{moment(n.at)}</span>
              </Link></li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** Troca a tela por um convite quando o plano não inclui o recurso. */
export function Feature({ name, title, text, children }: { name: string; title: string; text: string; children: React.ReactNode }) {
  const { data: me } = useMe();
  if (!me) return <Loading />;
  if (has(me, name)) return <>{children}</>;
  return (
    <div className="rounded-xl border border-line bg-paper"><Empty title={title} text={text}>
      {me.role === "admin" ? <Link href="/configuracoes/assinatura" className="font-medium text-brand underline">Ver planos com este recurso</Link> : <span className="text-soft">Fale com a administração da clínica.</span>}
    </Empty></div>
  );
}

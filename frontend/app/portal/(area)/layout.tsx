"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { Mark } from "@/components/logo";
import { useLogout } from "@/components/shell";
import { Empty, Loading, cx } from "@/components/ui";
import { useMe } from "@/lib/hooks";

const TABS = [["/portal", "Sessões"], ["/portal/pagamentos", "Pagamentos"], ["/portal/dados", "Meus dados"], ["/portal/seguranca", "Senha"]];
export default function Layout({ children }: { children: React.ReactNode }) {
  const { data: me, error } = useMe(), router = useRouter(), path = usePathname(), logout = useLogout("/portal/entrar");
  useEffect(() => { if (error?.status === 401) router.replace("/portal/entrar"); if (me && me.role !== "patient") router.replace("/painel"); }, [me, error, router]);
  if (error && error.status !== 401) return <Empty title="Portal indisponível" text={error.message} />;
  if (me?.role !== "patient") return <Loading />;
  return (
    <div className="mx-auto max-w-3xl px-4 pb-16">
      <header className="flex items-center gap-3 py-5"><Mark /><span className="min-w-0 flex-1 leading-tight"><b className="block truncate font-display text-lg font-semibold">{me.clinic.name}</b><span className="text-soft">Olá, {me.name.split(" ")[0]}</span></span><button type="button" onClick={logout} className="min-h-10 px-2 font-medium text-brand">Sair</button></header>
      <nav aria-label="Portal" className="mb-6 flex gap-1 overflow-x-auto border-b border-line">{TABS.map(([href, label]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined} className={cx("-mb-px border-b-2 px-3 py-2.5 font-medium whitespace-nowrap", path === href ? "border-brand text-brand-dark" : "border-transparent text-soft")}>{label}</Link>)}</nav>
      <main>{children}</main>
    </div>
  );
}

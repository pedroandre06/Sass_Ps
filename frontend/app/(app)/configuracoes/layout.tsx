"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { PageHead, cx } from "@/components/ui";
import { useMe, type Me } from "@/lib/hooks";

const TABS: [string, string, (m: Me) => boolean][] = [
  ["/configuracoes", "Consultório", (m) => m.role === "admin"], ["/configuracoes/minha-agenda", "Minha agenda", (m) => !!m.professional_id && m.role !== "receptionist"], ["/configuracoes/integracoes", "Integrações", (m) => m.role === "admin"],
  ["/configuracoes/assinatura", "Assinatura", (m) => m.role === "admin"], ["/configuracoes/seguranca", "Segurança", () => true], ["/configuracoes/auditoria", "Auditoria", (m) => m.role === "admin"],
];
export default function Layout({ children }: { children: React.ReactNode }) {
  const { data: me } = useMe(), path = usePathname();
  return (
    <>
      <PageHead title="Configurações" />
      <nav aria-label="Configurações" className="mb-6 flex gap-1 overflow-x-auto border-b border-line">{me && TABS.filter(([, , show]) => show(me)).map(([href, label]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined} className={cx("-mb-px border-b-2 px-3 py-2.5 font-medium whitespace-nowrap", path === href ? "border-brand text-brand-dark" : "border-transparent text-soft hover:text-ink")}>{label}</Link>)}</nav>
      {children}
    </>
  );
}

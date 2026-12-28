import Link from "next/link";
import { Logo } from "./logo";
export const Legal = ({ title, sections }: { title: string; sections: [string, string][] }) => (
  <main className="mx-auto max-w-2xl px-5 py-8"><Link href="/"><Logo /></Link><h1 className="mt-10 mb-3 text-3xl">{title}</h1><p className="mb-8 rounded-lg bg-warn-pale px-4 py-3 text-warn">Modelo inicial. Antes de vender, complete com os dados da sua empresa e peça a revisão de um advogado.</p>{sections.map(([h, p]) => <section key={h} className="mb-6"><h2 className="mb-1.5 text-lg">{h}</h2><p className="leading-relaxed">{p}</p></section>)}</main>
);

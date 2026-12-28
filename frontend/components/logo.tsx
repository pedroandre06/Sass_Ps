export const Mark = ({ className = "size-8" }: { className?: string }) => (
  <svg viewBox="0 0 32 32" className={className} aria-hidden>
    <rect width="32" height="32" rx="9" fill="#1c5d73" />
    <path d="M7 19.5c3.2 0 3.4-7 7-7s3.6 10 7 10c2.3 0 3.4-2.2 4-4" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
  </svg>
);
export const Logo = () => <span className="inline-flex items-center gap-2.5 font-display text-xl font-semibold tracking-tight"><Mark />Alento</span>;

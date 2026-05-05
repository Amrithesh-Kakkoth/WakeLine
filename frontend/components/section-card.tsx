export function SectionCard({
  title,
  eyebrow,
  children,
  className = "",
}: {
  title: string;
  eyebrow?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel grain relative overflow-hidden rounded-[1.75rem] p-6 shadow-panel ${className}`}>
      <div className="relative z-10">
        {eyebrow ? <p className="mb-2 text-xs uppercase tracking-[0.28em] text-clay">{eyebrow}</p> : null}
        <h2 className="font-[var(--font-heading)] text-3xl tracking-tight text-ink">{title}</h2>
        <div className="mt-5">{children}</div>
      </div>
    </section>
  );
}


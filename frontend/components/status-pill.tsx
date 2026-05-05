const toneMap: Record<string, string> = {
  starting: "bg-sand text-clay",
  running: "bg-clay/10 text-clay",
  sleeping: "bg-pine/10 text-pine",
  paused: "bg-amber-100 text-amber-700",
  completed: "bg-emerald-100 text-emerald-700",
  terminated: "bg-rose-100 text-rose-700",
};

export function StatusPill({ value }: { value: string }) {
  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold uppercase tracking-[0.22em] ${toneMap[value] ?? "bg-black/5 text-black/70"}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}


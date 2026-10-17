export default function ScoreBar({
  label, value, bold,
}: { label: string; value: number; bold?: boolean }) {
  const pct = Math.round((value || 0) * 100);
  return (
    <div className="flex items-center gap-3"><div className={`w-20 text-xs ${bold ? "text-white font-semibold": "text-slate-400"}`}>{label}
      </div><div className="flex-1 h-2 rounded-full bg-edge overflow-hidden"><div
          className={`h-full rounded-full ${bold ? "bg-accent": "bg-cyan"}`}
          style={{ width: `${pct}%` }}
        /></div><div className={`w-12 text-right font-mono text-xs ${bold ? "text-white font-semibold": "text-slate-300"}`}>{(value ?? 0).toFixed(3)}
      </div></div>);
}

interface ScoreBarProps {
  label: string;
  value: number;
  bold?: boolean;
  variant?: "primary" | "teal" | "amber" | "danger";
  showPercent?: boolean;
}

export default function ScoreBar({
  label,
  value,
  bold,
  variant,
  showPercent = false,
}: ScoreBarProps) {
  const clamped = Math.max(0, Math.min(1, value ?? 0));
  const pct = Math.round(clamped * 100);

  // Chọn màu thanh đo
  const getColor = () => {
    if (variant === "danger") return "bg-danger";
    if (variant === "amber") return "bg-amber";
    if (variant === "teal") return "bg-teal-light";
    if (bold) return "bg-accent-light";
    return "bg-slate-400";
  };

  return (
    <div className="flex items-center gap-3 py-0.5">
      <div
        className={`w-28 text-xs shrink-0 truncate ${
          bold ? "text-white font-semibold" : "text-slate-400 font-normal"
        }`}
        title={label}
      >
        {label}
      </div>

      <div className="flex-1 h-2 rounded-full bg-ink/80 border border-edge/60 overflow-hidden relative">
        <div
          className={`h-full rounded-full transition-all duration-300 ${getColor()}`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="w-16 text-right font-mono text-xs shrink-0 flex items-center justify-end gap-1">
        <span
          className={
            bold
              ? "text-white font-semibold text-xs"
              : "text-slate-300 font-normal text-xs"
          }
        >
          {clamped.toFixed(3)}
        </span>
        {showPercent && (
          <span className="text-[10px] text-slate-500">({pct}%)</span>
        )}
      </div>
    </div>
  );
}

export function Brand() {
  return (
    <span className="inline-flex items-center gap-3 text-xl font-semibold tracking-tight">
      <svg aria-hidden="true" width="36" height="36" viewBox="0 0 36 36" fill="none">
        <rect width="36" height="36" rx="11" fill="#3964ef"/>
        <path d="M9 9h5v8l8-4V9h5v18h-5v-9l-8 4v5H9z" fill="white"/>
        <circle cx="24.5" cy="7.5" r="3" fill="#ffbc66"/>
      </svg>
      HR System
    </span>
  );
}

export function Avatar({name}: {name: string}) {
  const words = name.trim().split(/\s+/);
  const initials = (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.slice(0,2)).toUpperCase();
  const tones = ["bg-teal-muted text-teal-light", "bg-accent-muted text-accent-light", "bg-amber-muted text-amber-light"];
  return <span aria-hidden="true" className={`hidden h-10 w-10 shrink-0 items-center justify-center rounded-full text-xs font-semibold sm:flex ${tones[name.length % tones.length]}`}>{initials}</span>;
}

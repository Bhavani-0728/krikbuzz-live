import { cn } from "../../lib/cn";

export interface LiveIndicatorProps {
  label?: string;
  active?: boolean;
  tone?: "light" | "dark";
  className?: string;
}

export function LiveIndicator({
  label = "Live",
  active = false,
  tone = "light",
  className,
}: LiveIndicatorProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider",
        tone === "dark"
          ? active
            ? "border-lime-accent/40 bg-lime-accent/15 text-lime-accent"
            : "border-white/15 bg-white/5 text-white/75"
          : active
            ? "border-pitch/30 bg-pitch/10 text-pitch"
            : "border-border-subtle bg-canvas text-ink-muted",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          active
            ? tone === "dark"
              ? "bg-lime-accent animate-pulse"
              : "bg-pitch animate-pulse"
            : tone === "dark"
              ? "bg-white/45"
              : "bg-ink-muted/60",
        )}
      />
      {label}
    </span>
  );
}

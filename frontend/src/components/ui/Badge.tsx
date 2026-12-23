import type { HTMLAttributes } from "react";
import { cn } from "../../lib/cn";

type BadgeVariant = "neutral" | "green" | "amber" | "dark" | "lime";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const variantClasses: Record<BadgeVariant, string> = {
  neutral: "bg-canvas text-ink-muted border-border-subtle",
  green: "bg-pitch/10 text-pitch border-pitch/25",
  amber: "bg-amber-highlight/15 text-[#8A5A17] border-amber-highlight/40",
  dark: "bg-surface-dark text-white border-surface-dark",
  lime: "bg-lime-accent/20 text-lime-accent border-lime-accent/35",
};

export function Badge({ variant = "neutral", className, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider",
        variantClasses[variant],
        className,
      )}
      {...props}
    />
  );
}

import type { HTMLAttributes } from "react";
import { cn } from "../../lib/cn";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  tone?: "light" | "dark";
}

export function Card({ tone = "light", className, ...props }: CardProps) {
  return (
    <div
      className={cn(
        "rounded-lg border shadow-[var(--shadow-card)]",
        tone === "dark"
          ? "bg-surface-dark text-white border-surface-dark-muted"
          : "bg-card text-ink border-border-subtle",
        className,
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("flex items-start justify-between gap-3 px-5 py-4 border-b", className)}
      {...props}
    />
  );
}

export function CardTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h2 className={cn("text-sm font-semibold tracking-tight", className)} {...props} />
  );
}

export function CardContent({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)} {...props} />;
}

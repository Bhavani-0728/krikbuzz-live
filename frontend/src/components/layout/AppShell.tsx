import { useQuery } from "@tanstack/react-query";
import { Sparkles, User } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { fetchHealth } from "../../lib/api";
import { cn } from "../../lib/cn";
import { LiveIndicator } from "../ui";
import { NAV_ITEMS } from "./navigation";

function BrandMark() {
  return (
    <div className="flex items-center gap-2.5">
      <div
        aria-hidden="true"
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-surface-dark text-lime-accent font-extrabold text-sm tracking-tight"
      >
        K
      </div>
      <div className="min-w-0">
        <p className="text-sm font-bold tracking-tight text-ink leading-none">
          Krikbuzz <span className="text-pitch">Live</span>
        </p>
        <p className="mt-1 text-[11px] text-ink-muted leading-none truncate">
          Every ball. Every moment.
        </p>
      </div>
    </div>
  );
}

export function AppShell() {
  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: fetchHealth,
    retry: 1,
    refetchInterval: 30_000,
  });

  const apiOnline = healthQuery.data?.status === "ok";
  const statusLabel = healthQuery.isLoading
    ? "Checking API"
    : apiOnline
      ? "API Online"
      : "API Offline";

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Desktop Sidebar */}
      <aside
        aria-label="Primary navigation"
        className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-60 lg:flex-col lg:border-r lg:border-border-subtle lg:bg-card"
      >
        <div className="flex h-16 items-center border-b border-border-subtle px-5">
          <BrandMark />
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pitch",
                  isActive
                    ? "bg-pitch/10 text-pitch"
                    : "text-ink-muted hover:bg-canvas hover:text-ink",
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="truncate">{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-border-subtle p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
              Backend
            </span>
            <LiveIndicator label={statusLabel} active={apiOnline} />
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-ink-muted">
            Day 1 foundation build. Match simulation &amp; WebSocket streaming arrive in Phase 3.
          </p>
        </div>
      </aside>

      {/* Mobile & Tablet Top Bar */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-2 border-b border-border-subtle bg-card/95 px-3 backdrop-blur-sm sm:px-4 lg:hidden">
        <BrandMark />
        <div className="flex items-center gap-1.5 sm:gap-2">
          <LiveIndicator
            label={apiOnline ? "API OK" : "Offline"}
            active={apiOnline}
            className="hidden sm:inline-flex"
          />
          <NavLink
            to="/ask"
            aria-label="Ask the Match"
            title="Ask the Match"
            className={({ isActive }) =>
              cn(
                "flex h-9 w-9 items-center justify-center rounded-md border transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pitch",
                isActive
                  ? "border-pitch/30 bg-pitch/10 text-pitch"
                  : "border-border-subtle bg-canvas text-ink-muted hover:text-ink",
              )
            }
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          </NavLink>
          <NavLink
            to="/profile"
            aria-label="Profile & Auth"
            title="Profile & Auth"
            className={({ isActive }) =>
              cn(
                "flex h-9 w-9 items-center justify-center rounded-md border transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pitch",
                isActive
                  ? "border-pitch/30 bg-pitch/10 text-pitch"
                  : "border-border-subtle bg-canvas text-ink-muted hover:text-ink",
              )
            }
          >
            <User className="h-4 w-4" aria-hidden="true" />
          </NavLink>
        </div>
      </header>

      {/* Main Content Area */}
      <div className="lg:pl-60">
        <main className="mx-auto max-w-6xl px-4 py-5 pb-24 sm:px-6 lg:px-8 lg:py-7 lg:pb-10">
          <Outlet />
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-border-subtle bg-card lg:hidden"
      >
        {NAV_ITEMS.filter((item) => item.mobilePrimary).map(({ to, shortLabel, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex min-h-14 flex-col items-center justify-center gap-1 px-1 py-2 text-[11px] font-medium transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-pitch",
                isActive ? "text-pitch" : "text-ink-muted hover:text-ink",
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="truncate">{shortLabel}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { Badge, Button, Card, CardContent, EmptyState } from "../components/ui";

export interface SectionStatusPageProps {
  section: string;
  title: string;
  phase: string;
  description: string;
  icon: ReactNode;
  requirements: string[];
}

export function SectionStatusPage({
  section,
  title,
  phase,
  description,
  icon,
  requirements,
}: SectionStatusPageProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">{section}</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">{title}</h1>
        </div>
        <Badge variant="neutral">{phase}</Badge>
      </div>

      <Card>
        <CardContent className="p-0">
          <EmptyState
            icon={icon}
            title="Not yet implemented in Day 1"
            description={description}
            action={
              <Link to="/">
                <Button variant="secondary" size="sm">
                  <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  Back to Match Centre
                </Button>
              </Link>
            }
          />
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Planned Capabilities
          </h2>
          <ul className="mt-3 grid gap-2 text-sm text-ink sm:grid-cols-2">
            {requirements.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2 rounded-md border border-border-subtle bg-canvas/70 px-3 py-2 text-xs leading-relaxed"
              >
                <span
                  aria-hidden="true"
                  className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-pitch"
                />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}

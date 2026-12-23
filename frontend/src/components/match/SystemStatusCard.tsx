import { useQuery } from "@tanstack/react-query";
import { Database, RefreshCw, Server } from "lucide-react";
import { fetchHealth } from "../../lib/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorState,
  Skeleton,
} from "../ui";

export function SystemStatusCard() {
  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: fetchHealth,
    retry: 1,
  });

  return (
    <Card>
      <CardHeader className="border-border-subtle">
        <div>
          <CardTitle>System Status</CardTitle>
          <p className="mt-0.5 text-xs text-ink-muted">Live check against GET /api/health</p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => void healthQuery.refetch()}
          disabled={healthQuery.isFetching}
          aria-label="Refresh backend health check"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${healthQuery.isFetching ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
        </Button>
      </CardHeader>

      <CardContent className="space-y-3">
        {healthQuery.isLoading ? (
          <div className="space-y-2.5">
            <Skeleton className="h-5 w-full" />
            <Skeleton className="h-5 w-3/4" />
          </div>
        ) : healthQuery.isError ? (
          <ErrorState
            title="Backend unreachable"
            description="Start the FastAPI server on port 8000 to verify /api/health."
            onRetry={() => void healthQuery.refetch()}
          />
        ) : (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2 text-sm">
              <span className="flex items-center gap-2 text-ink-muted">
                <Server className="h-4 w-4" aria-hidden="true" />
                FastAPI Service
              </span>
              <Badge variant="green">{healthQuery.data?.status ?? "unknown"}</Badge>
            </div>
            <div className="flex items-center justify-between gap-2 text-sm">
              <span className="flex items-center gap-2 text-ink-muted">
                <Database className="h-4 w-4" aria-hidden="true" />
                PostgreSQL + Alembic
              </span>
              <Badge variant="neutral">Configured</Badge>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

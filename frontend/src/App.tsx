import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ListOrdered, MessageSquare, Sparkles, Target, Trophy, User } from "lucide-react";
import { AppShell } from "./components/layout/AppShell";
import { MatchCentrePage } from "./pages/MatchCentrePage";
import { SectionStatusPage } from "./pages/SectionStatusPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<MatchCentrePage />} />
            <Route
              path="/commentary"
              element={
                <SectionStatusPage
                  section="Ball-by-Ball"
                  title="Chronological Delivery Feed"
                  phase="Phase 3 & 6"
                  description="This view will stream persisted, sequence-numbered deliveries grouped by over with highlights for wickets, boundaries, extras, and asynchronous AI commentary."
                  icon={<ListOrdered className="h-5 w-5" aria-hidden="true" />}
                  requirements={[
                    "Monotonic sequence numbers per match",
                    "WebSocket replay & duplicate suppression",
                    "Legal vs illegal delivery accounting",
                    "Async commentary without blocking balls",
                  ]}
                />
              }
            />
            <Route
              path="/predictions"
              element={
                <SectionStatusPage
                  section="Match Predictions"
                  title="Over Runs Predictions"
                  phase="Phase 5"
                  description="Authenticated fans will predict runs for the upcoming over using 0-5, 6-10, and 11+ buckets with backend-enforced locking."
                  icon={<Target className="h-5 w-5" aria-hidden="true" />}
                  requirements={[
                    "One prediction per fan per innings and over",
                    "Server-side lock when target over begins",
                    "10 pts exact, 3 pts adjacent scoring",
                    "Transaction-safe duplicate prevention",
                  ]}
                />
              }
            />
            <Route
              path="/leaderboard"
              element={
                <SectionStatusPage
                  section="Leaderboard"
                  title="Live Prediction Standings"
                  phase="Phase 5"
                  description="Real rankings computed strictly from scored prediction records in PostgreSQL — no fabricated entries."
                  icon={<Trophy className="h-5 w-5" aria-hidden="true" />}
                  requirements={[
                    "Rank, username, points, accuracy",
                    "Deterministic tie-breaking rule",
                    "Live refresh after over scoring",
                    "Honest empty state before predictions",
                  ]}
                />
              }
            />
            <Route
              path="/chat"
              element={
                <SectionStatusPage
                  section="Fan Zone"
                  title="Live Match Chat"
                  phase="Phase 5"
                  description="Match-specific real-time chat rooms with authentication, server-side rate limiting, and layered moderation."
                  icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
                  requirements={[
                    "5 messages per 10 seconds per user",
                    "Deterministic safety + AI moderation (HTTP 422)",
                    "Safe user-generated text rendering",
                    "Persistent message history",
                  ]}
                />
              }
            />
            <Route
              path="/ask"
              element={
                <SectionStatusPage
                  section="Ask the Match"
                  title="Grounded Match Q&A"
                  phase="Phase 6"
                  description="Ask questions answered strictly from stored match statistics in PostgreSQL. Unsupported questions will be declined honestly."
                  icon={<Sparkles className="h-5 w-5" aria-hidden="true" />}
                  requirements={[
                    "Database-first stats retrieval service",
                    "Zero fabricated numerical claims",
                    "Controlled intent-to-query mapping",
                    "Transparent fallback when LLM unavailable",
                  ]}
                />
              }
            />
            <Route
              path="/profile"
              element={
                <SectionStatusPage
                  section="Profile & Auth"
                  title="Account & Fan Activity"
                  phase="Phase 2"
                  description="Signup, login, bearer-token session handling, and role-based access control will be implemented in Phase 2."
                  icon={<User className="h-5 w-5" aria-hidden="true" />}
                  requirements={[
                    "POST /api/auth/signup & /api/auth/login",
                    "Secure password hashing",
                    "Backend-enforced fan and admin roles",
                    "My Match Activity summary",
                  ]}
                />
              }
            />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { AppShell } from "./components/layout/AppShell";
import { AuthProvider } from "./hooks/useAuth";
import { ChatPage } from "./pages/ChatPage";
import { CommentaryPage } from "./pages/CommentaryPage";
import { LeaderboardPage } from "./pages/LeaderboardPage";
import { MatchCentrePage } from "./pages/MatchCentrePage";
import { PredictionsPage } from "./pages/PredictionsPage";
import { ProfilePage } from "./pages/ProfilePage";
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
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<AppShell />}>
              <Route index element={<MatchCentrePage />} />
              <Route path="/commentary" element={<CommentaryPage />} />
              <Route path="/predictions" element={<PredictionsPage />} />
              <Route path="/leaderboard" element={<LeaderboardPage />} />
              <Route path="/chat" element={<ChatPage />} />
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
              <Route path="/profile" element={<ProfilePage />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;

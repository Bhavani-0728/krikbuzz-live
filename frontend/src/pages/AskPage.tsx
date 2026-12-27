import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Send, Sparkles } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
} from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { ApiError, askMatchQuestion } from "../lib/api";

interface QaItem {
  id: number;
  question: string;
  answer: string;
}

const SUGGESTED_QUESTIONS = [
  "Who is the top scorer?",
  "What is the current run rate?",
  "How many sixes have been hit?",
  "Which bowler has taken the most wickets?",
];

export function AskPage() {
  const { user, token } = useAuth();
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<QaItem[]>([]);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submitQuestion = async (rawQuestion: string) => {
    if (!token || asking) return;
    const trimmed = rawQuestion.trim();
    if (!trimmed) {
      setError("Please enter a question about the match.");
      return;
    }

    setAsking(true);
    setError(null);
    try {
      const res = await askMatchQuestion("demo", trimmed, token);
      setHistory((prev) => [
        { id: Date.now(), question: trimmed, answer: res.answer },
        ...prev,
      ]);
      setQuestion("");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not answer your question right now. Please try again.",
      );
    } finally {
      setAsking(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submitQuestion(question);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
            Ask the Match
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Grounded Match Q&amp;A
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Answers come strictly from persisted match data in PostgreSQL — never fabricated.
          </p>
        </div>
        <Badge variant="green">DB-Grounded</Badge>
      </div>

      <Card>
        <CardHeader className="border-border-subtle">
          <CardTitle>Ask about Match demo</CardTitle>
          <Sparkles className="h-4 w-4 text-pitch" aria-hidden="true" />
        </CardHeader>
        <CardContent className="space-y-4">
          {!user ? (
            <EmptyState
              icon={<Sparkles className="h-5 w-5" aria-hidden="true" />}
              title="Sign in to ask questions"
              description="Authenticated fans can query live scores, batter and bowler stats, overs, extras, and leaderboard standings."
              action={
                <Link to="/profile">
                  <Button variant="primary" size="sm">
                    Sign in / Sign up
                  </Button>
                </Link>
              }
            />
          ) : (
            <>
              <form onSubmit={handleSubmit} className="space-y-3">
                {error ? <ErrorState title="Unable to answer" description={error} /> : null}

                <div className="flex gap-2">
                  <label htmlFor="ask-input" className="sr-only">
                    Ask a question about the match
                  </label>
                  <input
                    id="ask-input"
                    type="text"
                    maxLength={500}
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    disabled={asking}
                    placeholder="Ask about score, top scorer, wickets, overs, extras..."
                    className="h-10 flex-1 rounded-md border border-border-subtle bg-card px-3 text-sm text-ink placeholder:text-ink-muted focus:border-pitch focus:outline-none focus:ring-2 focus:ring-pitch/25 disabled:opacity-60"
                  />
                  <Button type="submit" variant="primary" disabled={asking || !question.trim()}>
                    <Send className="h-4 w-4" aria-hidden="true" />
                    <span className="hidden sm:inline">{asking ? "Checking..." : "Ask"}</span>
                  </Button>
                </div>
              </form>

              <div className="flex flex-wrap gap-2">
                {SUGGESTED_QUESTIONS.map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    disabled={asking}
                    onClick={() => void submitQuestion(sample)}
                    className="rounded-sm border border-border-subtle bg-canvas px-2.5 py-1 text-xs font-medium text-ink-muted hover:border-pitch/40 hover:text-ink disabled:opacity-50 cursor-pointer"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {history.length > 0 ? (
        <div className="space-y-3">
          {history.map((item) => (
            <Card key={item.id}>
              <CardContent className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Question
                </p>
                <p className="text-sm font-medium text-ink">{item.question}</p>
                <div className="border-t border-border-subtle pt-2.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
                    Answer
                  </p>
                  <p className="mt-1 text-sm leading-relaxed text-ink">{item.answer}</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}
    </div>
  );
}

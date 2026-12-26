import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { MessageSquare, Send, Wifi, WifiOff } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Skeleton,
} from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useMatchSocket } from "../hooks/useMatchSocket";
import { ApiError, postChatMessage } from "../lib/api";

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export function ChatPage() {
  const { user, token } = useAuth();
  const { chatMessages, status, loading } = useMatchSocket("demo");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [rateLimitWarning, setRateLimitWarning] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token) return;
    const trimmed = text.trim();
    if (!trimmed) {
      setSendError("Please enter a message.");
      return;
    }

    setSending(true);
    setSendError(null);
    setRateLimitWarning(false);
    try {
      await postChatMessage("demo", trimmed, token);
      setText("");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          setRateLimitWarning(true);
        }
        setSendError(err.message);
      } else {
        setSendError("Could not send message. Please try again.");
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">Fan Zone</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Live Match Chat
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Moderated fan room · Max 5 messages per 10 seconds
          </p>
        </div>
        <Badge
          variant={status === "LIVE" ? "green" : status === "RECONNECTING" ? "amber" : "neutral"}
        >
          {status === "LIVE" ? (
            <Wifi className="h-3 w-3" aria-hidden="true" />
          ) : (
            <WifiOff className="h-3 w-3" aria-hidden="true" />
          )}
          {status}
        </Badge>
      </div>

      <Card className="flex flex-col overflow-hidden">
        <CardHeader className="border-border-subtle">
          <CardTitle>Match Room — demo</CardTitle>
          <Badge variant="neutral">{chatMessages.length} messages</Badge>
        </CardHeader>

        <CardContent className="min-h-72 max-h-[440px] overflow-y-auto p-0">
          {loading ? (
            <div className="p-5 space-y-3">
              <Skeleton className="h-12 w-2/3" />
              <Skeleton className="h-12 w-1/2" />
            </div>
          ) : chatMessages.length === 0 ? (
            <EmptyState
              icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
              title="No messages yet"
              description="Start the match conversation by posting a message below."
            />
          ) : (
            <ul className="divide-y divide-border-subtle">
              {chatMessages.map((msg) => (
                <li key={msg.id} className="px-5 py-3">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-xs font-semibold text-ink">{msg.user_name}</span>
                    <span className="text-[11px] tabular-nums text-ink-muted">
                      {formatTime(msg.created_at)}
                    </span>
                  </div>
                  <p className="mt-1 text-sm leading-relaxed text-ink break-words">{msg.text}</p>
                </li>
              ))}
            </ul>
          )}
        </CardContent>

        <div className="border-t border-border-subtle bg-canvas/50 p-4">
          {!user ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-ink-muted">
                Sign in to join the live match conversation.
              </p>
              <Link to="/profile">
                <Button variant="primary" size="sm">
                  Sign in to Chat
                </Button>
              </Link>
            </div>
          ) : (
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3">
              {sendError ? (
                <ErrorState
                  title={rateLimitWarning ? "Slow down — rate limited" : "Message not sent"}
                  description={sendError}
                />
              ) : null}

              <div className="flex gap-2">
                <label htmlFor="chat-input" className="sr-only">
                  Chat message
                </label>
                <input
                  id="chat-input"
                  type="text"
                  maxLength={500}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  disabled={sending}
                  placeholder="Share your reaction to the match..."
                  className="h-10 flex-1 rounded-md border border-border-subtle bg-card px-3 text-sm text-ink placeholder:text-ink-muted focus:border-pitch focus:outline-none focus:ring-2 focus:ring-pitch/25 disabled:opacity-60"
                />
                <Button type="submit" variant="primary" disabled={sending || !text.trim()}>
                  <Send className="h-4 w-4" aria-hidden="true" />
                  <span className="hidden sm:inline">{sending ? "Sending..." : "Send"}</span>
                </Button>
              </div>
              <p className="text-[11px] text-ink-muted">
                Posting as <span className="font-medium text-ink">{user.name}</span> ·{" "}
                {text.length}/500
              </p>
            </form>
          )}
        </div>
      </Card>
    </div>
  );
}

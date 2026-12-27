import { useState, type FormEvent } from "react";
import { LogOut, User } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorState,
} from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { ApiError } from "../lib/api";

export function ProfilePage() {
  const { user, login, signup, logout } = useAuth();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      if (mode === "signup") {
        await signup(name.trim(), email.trim(), password);
      } else {
        await login(email.trim(), password);
      }
      setPassword("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = () => {
    logout();
    setMode("login");
    setName("");
    setEmail("");
    setPassword("");
    setError(null);
  };

  return (
    <div className="space-y-6 max-w-xl">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
          Profile &amp; Auth
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
          {user ? "Your Account" : mode === "login" ? "Sign In" : "Create Fan Account"}
        </h1>
      </div>

      {user ? (
        <Card>
          <CardHeader className="border-border-subtle">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-md bg-surface-dark text-lime-accent">
                <User className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <CardTitle>{user.name}</CardTitle>
                <p className="text-xs text-ink-muted">{user.email}</p>
              </div>
            </div>
            <Badge variant={user.role === "ADMIN" ? "amber" : "green"}>{user.role}</Badge>
          </CardHeader>
          <CardContent className="flex items-center justify-between gap-3">
            <p className="text-xs text-ink-muted">
              You can now post in Fan Zone chat{user.role === "FAN" ? " and predict overs" : ""}.
            </p>
            <Button variant="secondary" size="sm" onClick={handleLogout}>
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              Sign Out
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader className="border-border-subtle">
            <CardTitle>{mode === "login" ? "Sign in to Krikbuzz Live" : "Join as a Fan"}</CardTitle>
            <div className="flex gap-1">
              <Button
                variant={mode === "login" ? "primary" : "ghost"}
                size="sm"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
              >
                Login
              </Button>
              <Button
                variant={mode === "signup" ? "primary" : "ghost"}
                size="sm"
                onClick={() => {
                  setMode("signup");
                  setError(null);
                }}
              >
                Sign Up
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
              {error ? <ErrorState title="Authentication error" description={error} /> : null}

              {mode === "signup" ? (
                <div className="space-y-1.5">
                  <label htmlFor="auth-name" className="text-xs font-medium text-ink">
                    Display Name
                  </label>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="h-10 w-full rounded-md border border-border-subtle bg-card px-3 text-sm text-ink focus:border-pitch focus:outline-none focus:ring-2 focus:ring-pitch/25"
                  />
                </div>
              ) : null}

              <div className="space-y-1.5">
                <label htmlFor="auth-email" className="text-xs font-medium text-ink">
                  Email
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="h-10 w-full rounded-md border border-border-subtle bg-card px-3 text-sm text-ink focus:border-pitch focus:outline-none focus:ring-2 focus:ring-pitch/25"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="auth-password" className="text-xs font-medium text-ink">
                  Password
                </label>
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={mode === "signup" ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="h-10 w-full rounded-md border border-border-subtle bg-card px-3 text-sm text-ink focus:border-pitch focus:outline-none focus:ring-2 focus:ring-pitch/25"
                />
              </div>

              <Button type="submit" variant="primary" className="w-full" disabled={submitting}>
                {submitting
                  ? "Please wait..."
                  : mode === "login"
                    ? "Sign In"
                    : "Create Fan Account"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api";

export interface HealthResponse {
  status: string;
}

export interface UserInfo {
  id: number;
  name: string;
  email: string;
  role: "FAN" | "ADMIN";
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: UserInfo;
}

export interface MatchInfo {
  id: string;
  title: string;
  team_a: string;
  team_b: string;
  batting_team: string | null;
  bowling_team: string | null;
  status: "UPCOMING" | "LIVE" | "INNINGS_BREAK" | "COMPLETED" | string;
  current_innings: number;
  total_overs: number;
  target: number | null;
  is_simulated: boolean;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface MatchListResponse {
  matches: MatchInfo[];
}

export interface BallEvent {
  type?: "ball";
  id: number;
  match_id: string;
  innings: number;
  over_number: number;
  ball_number: number;
  seq: number;
  batter: string;
  bowler: string;
  runs: number;
  extras: number;
  extra_type: string | null;
  total_runs: number;
  is_legal: boolean;
  is_wicket: boolean;
  wickets: {
    type?: string;
    player_out?: string;
    bowler?: string;
  } | null;
  commentary: string | null;
  commentary_source: string | null;
  created_at: string | null;
}

export interface BallListResponse {
  balls: BallEvent[];
}

export type PredictionBucket = "0-5" | "6-10" | "11+";

export interface PredictionRecord {
  id: number;
  match_id: string;
  user_id: number;
  cycle: number;
  innings: number;
  over: number;
  over_number: number;
  bucket: PredictionBucket;
  actual_runs: number | null;
  actual_bucket: PredictionBucket | null;
  points_awarded: number | null;
  scored_at: string | null;
  created_at: string;
}

export interface PredictionListResponse {
  predictions: PredictionRecord[];
}

export interface LeaderboardEntry {
  rank: number;
  user_id: number;
  username: string;
  name: string;
  total_points: number;
  correct_predictions: number;
  adjacent_predictions: number;
  scored_predictions: number;
  total_predictions: number;
}

export interface LeaderboardResponse {
  match_id: string;
  leaderboard: LeaderboardEntry[];
}

export interface ChatMessage {
  type?: "chat";
  id: number;
  match_id: string;
  user_id: number;
  user_name: string;
  text: string;
  created_at: string;
}

export interface ChatHistoryResponse {
  messages: ChatMessage[];
}

export class ApiError extends Error {
  status: number;
  retryAfter?: string;

  constructor(message: string, status: number, retryAfter?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

async function parseError(response: Response): Promise<ApiError> {
  let message = `Request failed with status ${response.status}`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") {
      message = body.detail;
    }
  } catch {
    // Keep fallback message
  }
  const retryAfter = response.headers.get("Retry-After") ?? undefined;
  return new ApiError(message, response.status, retryAfter);
}

export async function apiGet<T>(path: string, token?: string | null): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_BASE_URL}${path}`, { headers });
  if (!response.ok) {
    throw await parseError(response);
  }
  return (await response.json()) as T;
}

export async function apiPost<T>(
  path: string,
  body: unknown,
  token?: string | null,
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Content-Type": "application/json",
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw await parseError(response);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/health");
}

export function fetchMatches(): Promise<MatchListResponse> {
  return apiGet<MatchListResponse>("/matches");
}

export function fetchMatchBalls(matchId: string, since = 0): Promise<BallListResponse> {
  return apiGet<BallListResponse>(
    `/matches/${encodeURIComponent(matchId)}/balls?since=${encodeURIComponent(String(since))}`,
  );
}

export function signupUser(name: string, email: string, password: string): Promise<AuthResponse> {
  return apiPost<AuthResponse>("/auth/signup", { name, email, password });
}

export function loginUser(email: string, password: string): Promise<AuthResponse> {
  return apiPost<AuthResponse>("/auth/login", { email, password });
}

export function fetchMe(token: string): Promise<UserInfo> {
  return apiGet<UserInfo>("/auth/me", token);
}

export function submitPrediction(
  matchId: string,
  payload: { innings: number; over: number; bucket: PredictionBucket },
  token: string,
): Promise<PredictionRecord> {
  return apiPost<PredictionRecord>(
    `/matches/${encodeURIComponent(matchId)}/predictions`,
    payload,
    token,
  );
}

export function fetchMyPredictions(
  matchId: string,
  token: string,
): Promise<PredictionListResponse> {
  return apiGet<PredictionListResponse>(
    `/matches/${encodeURIComponent(matchId)}/predictions/me`,
    token,
  );
}

export function fetchLeaderboard(matchId: string): Promise<LeaderboardResponse> {
  return apiGet<LeaderboardResponse>(`/matches/${encodeURIComponent(matchId)}/leaderboard`);
}

export function fetchChatHistory(matchId: string, limit = 50): Promise<ChatHistoryResponse> {
  return apiGet<ChatHistoryResponse>(
    `/matches/${encodeURIComponent(matchId)}/chat?limit=${encodeURIComponent(String(limit))}`,
  );
}

export interface AskResponse {
  answer: string;
}

export function postChatMessage(
  matchId: string,
  text: string,
  token: string,
): Promise<ChatMessage> {
  return apiPost<ChatMessage>(
    `/matches/${encodeURIComponent(matchId)}/chat`,
    { text },
    token,
  );
}

export function askMatchQuestion(
  matchId: string,
  question: string,
  token: string,
): Promise<AskResponse> {
  return apiPost<AskResponse>(
    `/matches/${encodeURIComponent(matchId)}/ask`,
    { question },
    token,
  );
}

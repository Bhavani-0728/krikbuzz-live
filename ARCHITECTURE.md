# Krikbuzz Live — System Architecture

## 1. Overview

Krikbuzz Live is a real-time cricket match centre built with a React frontend, FastAPI backend, and PostgreSQL database.

The system supports live simulated cricket deliveries, WebSocket streaming, user authentication, over predictions, leaderboard scoring, fan chat, AI commentary, and grounded match questions.

### Core architectural principle

**PostgreSQL is the single source of truth.**

All match statistics and delivery records are generated and maintained by backend services. AI services only enrich persisted match information and cannot modify authoritative match scores.

---

## 2. High-Level Architecture

```mermaid
flowchart TD
    A[React Frontend] -->|REST API| B[FastAPI Backend]
    A <-->|WebSocket| C[WebSocket Event Hub]

    B --> D[Authentication Service]
    B --> E[Match Service]
    B --> F[Prediction Service]
    B --> G[Chat Service]
    B --> H[Ask Match Service]

    E --> I[Match Simulator]
    I --> J[Scoring Engine]
    J --> K[(PostgreSQL - Supabase)]

    K --> C
    C --> A

    J --> L[Commentary Batcher]
    L --> M[Google Gemini API]
    M --> N[Commentary Validation]
    N --> K
    N --> C

    G --> O[Chat Moderation]
    O --> M
```

---

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| ORM | SQLAlchemy |
| Database | PostgreSQL |
| Database hosting | Supabase |
| Migrations | Alembic |
| Authentication | JWT and Bcrypt |
| Real-time communication | Native WebSockets |
| AI integration | Google Gemini API |
| Automated testing | Pytest |
| Frontend hosting | Vercel |
| Backend hosting | Render |

---

## 4. Backend Architecture

The FastAPI backend separates responsibilities into services, API routes, database models, and background processing.

### Authentication Service

Responsibilities:

- Register new fan accounts.
- Hash passwords using Bcrypt.
- Authenticate users and issue JWT tokens.
- Validate bearer tokens.
- Enforce server-side `FAN` and `ADMIN` roles.

Public registration always creates a `FAN` account. Administrative privileges are provisioned through a controlled process.

### Match Service

Responsibilities:

- Retrieve match metadata.
- Retrieve persisted deliveries.
- Support sequence-based delivery history.
- Provide match information for frontend hydration and AI context.

### Scoring Engine

The scoring engine processes each delivery and maintains:

- Total runs.
- Wickets.
- Legal deliveries.
- Over and ball progression.
- Current innings.
- Run rate.
- Match-cycle transitions.

Illegal deliveries are handled separately from legal-ball progression.

### Match Simulator

The simulator continuously generates deliveries for the simulated `demo` match.

Its responsibilities include:

- Generating cricket delivery outcomes.
- Maintaining delivery sequence progression.
- Updating innings and match state.
- Persisting deliveries.
- Triggering real-time broadcasting.
- Enqueuing deliveries for asynchronous AI commentary.

The simulator uses a configurable delivery interval.

---

## 5. Database Architecture

PostgreSQL stores all persistent application data.

### Main entities

| Entity | Responsibility |
|---|---|
| User | User identity, credentials, and roles |
| Match | Match metadata, teams, innings, and status |
| Ball | Individual delivery records and scoring information |
| Prediction | User predictions for upcoming overs |
| Chat Message | Persistent fan chat messages |

### Important relationships

```mermaid
erDiagram
    USER ||--o{ PREDICTION : makes
    USER ||--o{ CHAT_MESSAGE : sends
    MATCH ||--o{ BALL : contains
    MATCH ||--o{ PREDICTION : receives
    MATCH ||--o{ CHAT_MESSAGE : contains

    USER {
        int id PK
        string name
        string email
        string hashed_password
        string role
    }

    MATCH {
        string id PK
        string team_a
        string team_b
        string status
        int current_innings
        int total_overs
    }

    BALL {
        int id PK
        string match_id FK
        int innings
        int seq
        int runs
        int total_runs
        boolean is_legal
        boolean is_wicket
    }

    PREDICTION {
        int id PK
        int user_id FK
        string match_id FK
        int innings
        int over_number
        string bucket
    }

    CHAT_MESSAGE {
        int id PK
        int user_id FK
        string match_id FK
        string text
    }
```

The schema is managed using Alembic migrations.

Delivery sequence numbers are unique within a match, allowing clients to retrieve missed deliveries without relying on timestamps.

---

## 6. Real-Time WebSocket Architecture

The WebSocket event hub distributes committed match events to connected clients.

### Initial connection

1. The frontend retrieves match metadata and delivery history through REST.
2. It establishes a WebSocket connection with the match ID and last received sequence number.
3. The backend registers the connection for incoming events.
4. The backend retrieves persisted deliveries whose sequence numbers are greater than the supplied sequence.
5. Missing deliveries are replayed in ascending order.
6. The client continues receiving live events.

### Reconnection flow

```mermaid
sequenceDiagram
    participant F as Frontend
    participant W as WebSocket Hub
    participant D as PostgreSQL
    participant S as Simulator

    F->>W: Connect with matchId and since=seq
    W->>D: Register and retrieve missed deliveries
    D-->>W: Ordered persisted deliveries
    W-->>F: Replay missed deliveries
    S->>D: Persist new delivery
    S->>W: Broadcast committed delivery
    W-->>F: Live delivery event
```

### Reliability measures

- Sequence-based replay.
- Ascending event order.
- Duplicate-event filtering.
- Automatic reconnection.
- Bounded per-client event queues.
- Database persistence before broadcasting.
- Heartbeat handling.

This design allows a disconnected fan to recover missed deliveries after reconnecting.

---

## 7. Prediction and Leaderboard Architecture

Fans predict the scoring bucket for an upcoming over.

Available buckets:

- `0–5`
- `6–10`
- `11+`

### Prediction lifecycle

1. A fan submits a prediction before an over begins.
2. The backend validates the requested bucket.
3. A uniqueness constraint prevents multiple predictions for the same fan and over.
4. Predictions lock when the over starts.
5. After the over completes, the backend calculates its total runs.
6. The prediction is evaluated and points are awarded.

### Scoring

| Result | Points |
|---|---:|
| Exact bucket | 10 |
| Adjacent bucket | 3 |
| Other bucket | 0 |

The leaderboard aggregates earned points and ranks participating fans.

Scoring and evaluation are handled by backend logic rather than AI.

---

## 8. Fan Chat and Moderation

The chat service handles incoming messages.

Processing flow:

1. Authenticate the fan.
2. Validate message content.
3. Apply per-user rate limiting.
4. Perform baseline moderation checks.
5. Use Gemini-assisted moderation where applicable.
6. Reject prohibited messages with HTTP 422.
7. Persist accepted messages.
8. Broadcast accepted messages to connected clients.

The configured rate limit is five messages per user within ten seconds.

---

## 9. AI Commentary Architecture

AI commentary operates independently of the scoring engine.

### Processing flow

1. A delivery is generated and persisted.
2. The simulator enqueues the delivery for commentary generation.
3. The commentary batcher collects delivery facts.
4. A batch is sent to the configured Gemini model.
5. The response is parsed and validated.
6. Each valid commentary line is associated with its delivery sequence.
7. Commentary is persisted and broadcast as an individual event.

### Batching

The batcher uses configurable:

- Batch size.
- Maximum waiting time.
- Retry cooldown.
- Exponential backoff.

The current deployed configuration groups up to six deliveries, with a maximum waiting period of fifteen seconds.

### Failure handling

When Gemini is unavailable, a request fails, or quota limits are exceeded:

- The existing fallback commentary is retained.
- Invalid or incomplete AI responses are not accepted.
- Match simulation continues.
- Scoring and WebSocket delivery streaming remain independent of AI availability.

This prevents AI failures from interrupting the core match experience.

---

## 10. Ask the Match Architecture

Ask the Match provides natural-language access to persisted match information.

### Processing flow

1. Receive the fan's question.
2. Retrieve relevant match and delivery context.
3. Handle supported numerical questions deterministically.
4. Use Gemini for other supported natural-language questions.
5. Validate the response against available match information.
6. Return an answer or refuse unsupported questions.

### Grounding principle

The AI does not invent unavailable match statistics.

Questions unrelated to the available match data or asking for unknown facts should not receive fabricated answers.

---

## 11. Deployment Architecture

| Component | Hosting |
|---|---|
| React frontend | Vercel |
| FastAPI backend | Render |
| PostgreSQL | Supabase |
| AI services | Google Gemini API |

### Production data flow

```text
Browser
   |
   +------ HTTPS REST ------> Render / FastAPI
   |
   +------ WSS -------------> Render / WebSocket
                                  |
                                  +----> Supabase PostgreSQL
                                  |
                                  +----> Gemini API
```

Production secrets are configured through hosting environment variables rather than committed to source control.

---

## 12. Engineering Decisions and Trade-offs

### PostgreSQL as the source of truth

Persisting deliveries before broadcasting ensures that reconnecting clients can recover events from the database.

### REST plus WebSockets

REST provides initial state and historical data, while WebSockets provide low-latency live updates.

### Asynchronous AI processing

AI commentary is separated from the scoring path to prevent external API latency from delaying match simulation.

### Commentary batching

Batching reduces the number of Gemini requests compared with making an independent request for every delivery. The trade-off is a short delay while collecting deliveries.

### Fallback commentary

Fallback responses maintain commentary availability when the external AI service is unavailable or rate-limited.

### SQLite-based automated tests

Automated tests use an isolated SQLite database to avoid modifying production Supabase data. PostgreSQL integration and migration behavior are verified separately.

---

## 13. Scalability Considerations

The current implementation supports a simulated live match and multiple connected fans through the WebSocket event hub.

For larger deployments, potential improvements include:

- Redis Pub/Sub for distributing events across multiple backend instances.
- Horizontal scaling of stateless API instances.
- Connection management and WebSocket load balancing.
- Database connection pooling and query optimization.
- Background workers for AI processing.
- Global Gemini request coordination and quota management.

These improvements would help support larger concurrent audiences while keeping PostgreSQL authoritative.

---

## 14. Summary

Krikbuzz Live combines persistent cricket match data, real-time event streaming, prediction scoring, fan interaction, and AI-assisted features.

The architecture keeps core scoring and application logic deterministic while using AI as an independent enrichment layer.

This separation improves data consistency, fault tolerance, and the reliability of the live match experience.
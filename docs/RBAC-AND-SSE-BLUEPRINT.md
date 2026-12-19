# RBAC, Governance & SSE Streaming Blueprint

## 1. Four-Tier Clearance Matrix

Implemented in `services/api-laravel/app/Security/ClearancePolicy.php` and enforced at the SQL layer in `HybridRetriever::buildPgVectorSql()`.

| Tier | Rank | Allowed Document Access | Typical Use Case |
|---|---:|---|---|
| `general` | 1 | `general` only | Public handbooks, published FAQs |
| `internal` | 2 | `general`, `internal` | Operational SOPs, staff HR policies |
| `restricted` | 3 | `general`, `internal`, `restricted` | Legal reviews, vendor contracts, compliance drafts |
| `confidential` | 4 | All 4 tiers | Executive memos, board resolutions, sensitive investigations |

### Fail-Closed Invariants
- Inactive accounts (`is_active = false`) lose **all** document, chat, and admin access immediately.
- Unknown or missing clearance labels evaluate to **denied** (or throw `InvalidArgumentException` when constructing SQL queries).
- Admins manage the document vault and user quotas (`ClearancePolicy::canManageVault()`), **never** another user's private Q&A transcripts (`ClearancePolicy::canReadPrivateQuery()` enforces strict owner equality using `hash_equals`).

---

## 2. Role Capabilities

| Action | `reader` | `analyst` | `admin` |
|---|:-:|:-:|:-:|
| View / search documents within `max_clearance` | Yes | Yes | Yes |
| Run private SSE Q&A & policy comparisons | Yes | Yes | Yes |
| Download watermarked controlled PDF copy | Yes | Yes | Yes |
| Run private draft compliance audits | Yes | Yes | Yes |
| Read another user's private chat transcript | **No** | **No** | **No** |
| Upload, edit, reindex, or delete vault documents | No | No | Yes |
| View aggregate usage analytics & audit logs | No | No | Yes |
| Create/update/deactivate users & daily quotas | No | No | Yes |

---

## 3. Brute-Force Login Throttle

`App\Security\LoginThrottler` implements a sliding-window limiter keyed by `sha256(lowercase(email) | ip)`:

- Default threshold: **5 failed attempts per 60-second window**.
- Separate IP addresses or emails do not lock out unrelated users.
- Successful authentication clears the failure bucket immediately.
- Blocked attempts return `429 Too Many Requests` with `Retry-After` computed from the oldest in-window failure.

---

## 4. SSE Streaming Wire Contract

Endpoint: `POST /api/queries/stream` (requires `auth:sanctum` + `active` middleware).

Required response headers (set by `SseEventEncoder::streamHeaders()`):

```http
Content-Type: text/event-stream; charset=UTF-8
Cache-Control: no-cache, no-store, must-revalidate
X-Accel-Buffering: no
Connection: keep-alive
```

Nginx matches `location = /api/queries/stream` with `proxy_buffering off;`, `fastcgi_buffering off;`, and `gzip off;` so every frame flushes immediately.

### Allowed Event Types (Strict Allowlist)

| Event | When Emitted | Example Payload |
|---|---|---|
| `sources` | Immediately after hybrid retrieval (before LLM generation) | `{"citations":[{"document_id":"...","page_number":2,"section_hint":"Article 14","version_status":"active"}]}` |
| `token` | Per streamed Ollama NDJSON chunk | `{"delta":"According to Article 14..."}` |
| `citation` | When a grounded clause reference is resolved mid-stream | `{"document_id":"...","page_number":2,"article":"14"}` |
| `done` | After private query persistence completes | `{"query_id":"...","latency_ms":4120,"model":"qwen2.5:7b"}` |
| `error` | On bounded timeout or backend failure (never leaks stack traces) | `{"code":"inference_timeout","message":"Local model timed out."}` |

Unknown event names throw `InvalidArgumentException` in `SseEventEncoder::encode()` to prevent SSE frame injection.

---

## 5. Superseded vs. Active Policy Comparison Flow

1. Documents link via `superseded_by_document_id` and `version_status` (`active`, `amendment`, `superseded`).
2. When both superseded and active chunks match a query, `HybridRetriever::balanceVersionCoverage()` reserves up to half of `top_k` slots for each lineage so the model compares the change accurately instead of citing only the newer document.
3. UI surfaces a red banner when viewing any `superseded` PDF with a one-click jump to its active successor.

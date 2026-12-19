# Security & Air-Gap Hardening Checklist

Aligned with OWASP Top 10 and OWASP Top 10 for LLM Applications.

## Authentication, Authorization & Isolation
- [x] **No unauthenticated write or parse routes:** `POST /parse` and `POST /watermark` require `X-Internal-Api-Key` verified with `hmac.compare_digest`.
- [x] **Fail-fast secrets:** `docker-compose.yml` uses `${VAR:?message}` — refuses to start with empty or missing `DB_PASSWORD`, `APP_KEY`, or `INTERNAL_API_KEY`. Zero default weak passwords.
- [x] **Pre-filtered RBAC retrieval:** `clearance_level` is enforced inside SQL `WHERE` clauses before HNSW vector scoring.
- [x] **Private transcript isolation:** `ClearancePolicy::canReadPrivateQuery()` blocks cross-user reads including by admins.
- [x] **Sliding-window login throttle:** 5 failed attempts / 60s per email + IP hash.
- [x] **Password hashing:** Production Laravel uses Argon2id / bcrypt via `password_hash` (never plaintext or reversible encryption).

## File Upload & Parser Safety
- [x] **PDF magic-byte verification:** Rejects payloads lacking the `%PDF-` signature before invoking PyMuPDF or Tesseract.
- [x] **Bounded upload size:** `MAX_PDF_BYTES` enforced in both Nginx (`client_max_body_size 52M`) and FastAPI (`file.read(max_bytes + 1)`).
- [x] **Path traversal guard:** `sanitize_filename()` strips directory separators, handles `../../../.pdf`, and enforces safe ASCII stems.
- [x] **Header / watermark control-char sanitization:** `sanitize_label()` strips `\r`, `\n`, and ASCII control bytes to prevent injection.
- [x] **Dynamic download watermarking:** PyMuPDF stamps diagonal banner + recipient identity + UTC timestamp on controlled downloads.

## Container & Network Hardening
- [x] **Air-gapped internal network:** `internal_net` uses `internal: true` so DB, parser, worker, and Ollama have no outbound internet access.
- [x] **Localhost edge bind:** `nginx` binds `127.0.0.1:${APP_PORT}:8080` behind an operator-managed TLS reverse proxy.
- [x] **Non-root runtime users:** `appuser` (UID `10001`) for PHP-FPM, `parser` (UID `10002`) for FastAPI.
- [x] **Read-only filesystems & `no-new-privileges`:** Enabled on `parser` (with `noexec,nosuid` tmpfs) and `nginx`.
- [x] **Security response headers:** `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `CSP`.

## LLM / RAG-Specific Protections
- [x] **Zero external cloud telemetry:** All embeddings (`bge-m3`) and completions (`qwen2.5`) stay strictly on localhost/internal Docker DNS.
- [x] **Bounded prompt & query lengths:** Controller validates `question` (`min:3, max:2000`) and `top_k` (`1..16`).
- [x] **Citation grounding:** UI returns exact page numbers and section hints so human reviewers verify claims directly in the PDF.
- [ ] **Production operator task:** Place a corporate TLS proxy (Nginx/Caddy/Traefik) with HSTS and corporate SSO/OIDC or MFA in front of port `8088`.
- [ ] **Production operator task:** Configure encrypted off-host PostgreSQL dumps + document vault backups with tested restore drills.
- [ ] **Production operator task:** Add automated prompt-injection evaluation fixtures if ingesting untrusted external PDFs.

## Automated CI Gate
- `scripts/leak_scan.py --strict` runs on every push/PR to catch private keys, API tokens, hardcoded `DB_PASSWORD` literals, weak compose defaults, and committed `.env` files.

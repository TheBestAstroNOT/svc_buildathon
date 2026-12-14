# GrowthPilot X backend

Python 3.11, FastAPI, HTTPX, Pydantic, Google GenAI, scikit-learn TF-IDF, PyPDF and RapidFuzz. Run from the repository root in PowerShell.

```powershell
# First setup only, if .venv does not exist
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Run the backend suite from the root
.venv\Scripts\python.exe -m pytest -q backend/tests

# Development
Set-Location backend
../.venv/Scripts/python.exe -m app.demo
../.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The prepared Windows environment already includes the packages. If your machine uses uv, the equivalent setup is `uv venv --python 3.11 .venv` followed by `uv pip install -r backend/requirements.txt` from the root.
Open [Swagger](http://127.0.0.1:8000/docs) or [ReDoc](http://127.0.0.1:8000/redoc). Health is a liveness check only. The [OpenAPI snapshot](../contracts/openapi.json) documents request and response types. The [response models](app/responses.py) restrict returned database columns. Record amounts use JSON numbers, while aggregated monetary totals use decimal strings. Missing amounts and undefined rates remain null. Error detail is a message or a list of validation locations and issue types. A failed response check returns HTTP 500 with a generic message.

## Configuration and first workspace

See [the settings definition](app/config.py). Keep credentials out of Git and client code. Settings precedence from highest to lowest is process environment, local.env, .env.resend, .env.gemini, .env. All four files are ignored at the repository root. Restart FastAPI after changing settings. Set `SUPABASE_URL` to the project HTTPS URL, `SUPABASE_ANON_KEY` to the publishable or anon key and `SUPABASE_SERVICE_ROLE_KEY` to the backend secret or service-role key. MCP credentials are independent. Set FRONTEND_URL to one exact allowed origin.

1. Use a provisioned Supabase Auth user and an active business_members row. Workspace creation and initial owner assignment are administrative steps. The backend does not self-grant membership.
2. Authenticate via Supabase Auth. Supply the user access token in Swagger's Authorize dialog. GET /api/v1/businesses lists workspaces through the caller's RLS policies.
3. Set X-Business-UUID on each workspace request. Every protected request checks the access token and active membership. The server uses an explicitly scoped service role for workspace operations. Viewers can read, editors can modify CRM data, and owners manage knowledge, generate grounded copy and approve communications.
4. Use POST /api/v1/leads/import/preview with JSON containing csv_text. Send the same CSV to /confirm to recheck contacts and insert accepted rows. The importer skips possible duplicates, never updates existing consent and accepts at most 1,000 rows. Concurrent imports are not serialized.
5. GET /api/v1/analytics/overview?origin=DEMO selects fictional campaign outcomes. The lead funnel and follow-up counts apply to the whole workspace. Unknown costs and undefined conversion rates remain null.

GET /api/v1/analytics/campaigns returns a comparison across campaigns. The origin filter applies to recorded outcomes and to interaction counts on the overview. It defaults to OBSERVED. Budgets and allocations are workspace plans. An unallocated campaign has a null estimated cost. PATCH requests for products and the current business accept just the changed fields.

## Demo data

SkillForge Academy is populated on the GrowthPilot X project. Do not replay
the seed there. Get the workspace UUID from GET /api/v1/businesses after login.
Its 500 fictional leads include 50 at the converted stage. Of those,
43 have attributed campaign conversion events. Use `origin=DEMO` for
campaign reports. The seven other converted leads have no attribution.
An active demo owner was provisioned separately via Auth. The optional local login
file demo-owner.env is absent from this checkout. Keep that file off shared drives
and out of version control. The fictional email cannot receive password resets.
The hosted catalog was added through the authenticated API, so its document
UUID differs from the deterministic replay. Both contain five documents.

Running `python -m app.demo` from backend generates ignored files under generated/. It never connects to Supabase. The SQL is a single transaction for a dedicated demo workspace after migrations 001–011. Do not run it twice. The dataset uses a fixed 14 December 2026 reference date. It has no Auth users, active jobs, fabricated provider successes, probabilities or SHAP values. The accompanying import.csv includes duplicates.

After review, an administrator can associate an existing test Auth user with the generated workspace by inserting the corresponding business_uuid and user_uuid into business_members with role OWNER. Check the exact UUIDs before doing so. Until that is done the workspace is hidden by RLS.

## Intelligence integration

FastAPI registers [backend adapters](app/engine.py) for the intelligence package from commit `c3e5ce4`. The team source and model stay outside this branch. The base API uses Python 3.11. For model inference use the isolated Python 3.12 environment with the training version of scikit-learn. Python 3.11 with scikit-learn 1.9.1 raises estimator compatibility warnings.

For a fresh Windows checkout, fetch the intelligence branch and place the trusted GrowthPilotX_Intelligence_Complete_v1.0.zip in the ignored `backend/generated/` folder as `intelligence-v1.zip`. Never load an untrusted joblib bundle. Run these commands from the project root. The preparation script checks the manifest, commit and pinned model digest. It copies reviewed Python sources from Git into the ignored .venv directory and places the model and metadata in artifacts/models. It refuses to overwrite different files.

```powershell
git fetch origin feature/intelligence
uv venv --python 3.12 backend/generated/runtime312
$py = "backend/generated/runtime312/Scripts/python.exe"
uv pip install --python $py -r backend/requirements-intelligence.txt
& $py backend/prepare_intelligence.py
$env:PYTHONPATH = "$PWD/backend;$PWD/.venv"
& $py -m pytest -q backend/tests
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On this machine the runtime and bundle are prepared. Reuse the last four commands after setting `$py`. The integrated tests need the engine, and reference replay needs the ZIP. Check skipped tests when testing other environments.

Two independent server settings default to unset. Set `ML_COMPATIBLE_BUSINESS_UUID` only for a workspace whose acquisition categories, website time units and feature meanings are compatible with training. Set `VERIFIED_HISTORY_BUSINESS_UUID` only when the workspace's consent and contact records are authoritative. Restart after changing settings. For the isolated SkillForge simulation both settings were supplied in process only. Unverified history blocks outbound choices. Phone consent is unknown, so the solver considers email actions only.

POST `/api/v1/predictions/{uid}/score` optionally accepts an evidence object with purchase_intent, engagement_level, product_suitability, response_behavior and days_since_last_interaction. Use only documented CRM evidence. POST `/api/v1/predictions/batch` accepts up to 100 lead_uuids and an optional evidence dictionary keyed by lead UUID. The adapter preserves missing features. MODEL results include native CatBoost SHAP in log odds and source validation scope. HEURISTIC results have no probability or SHAP. Sparse evidence produces a cold-start segment. Converted and lost leads return 422. A model load failure returns 503.

POST `/api/v1/campaigns/{uid}/optimise` uses current scores, product economics, the INR budget and a shared contact snapshot. Conflicting outreach and cooldowns block selection. Review scenario assumptions and analytical risk on the campaign before approving. The solver uses assumed response rates. Its projected contribution stays separate from recorded campaign events. The follow-up workflow rechecks policy at approval, scheduling and dispatch.

Campaign planning saves the solver output in the draft's assumptions under the reserved key `_pending_allocation_v1`. The API checks the campaign revision when claiming and finalising the draft. It marks the campaign PLANNED and clears the temporary entry only after verifying the target batch. Retry the same optimise request after a timeout. A retry resumes the saved allocation or returns the existing planned targets. Conflicting targets and older empty PLANNED campaigns require review. These writes use separate REST requests, so a draft may temporarily have targets. Only approved or active campaigns can generate linked communications.

## Content and delivery

### Railway deployment

The SkillForge demo API runs at [https://api-production-35a14b60.up.railway.app](https://api-production-35a14b60.up.railway.app). The deployed service currently allows browser requests from `http://localhost:3000`. Update `FRONTEND_URL` to the team's deployed frontend origin when it is available.

### API request limits

Each rolling 60-second window allows the following requests by default. Change these settings through backend environment variables and restart the service.

| Environment variable | Default per minute | Applies to |
|---|---:|---|
| `API_REQUESTS_PER_USER_PER_MINUTE` | 120 | Authenticated API requests per Supabase user |
| `GEMINI_REQUESTS_PER_USER_PER_MINUTE` | 4 | Gemini attempts per user across workspaces |
| `GEMINI_REQUESTS_PER_WORKSPACE_PER_MINUTE` | 8 | Gemini attempts shared by workspace members |
| `GEMINI_REQUESTS_PER_SERVICE_PER_MINUTE` | 12 | Gemini attempts shared across the API process |

Content generation, single follow-ups, campaign batches and AI reply classification share the Gemini budgets. A campaign batch that generates one shared draft uses one attempt. Local rule-based reply classification uses only the ordinary API budget. Each attempted Gemini call consumes capacity and the SDK does not automatically retry it.

Local limits return HTTP 429 with `Retry-After` in seconds, which browser clients can read. Gemini server errors and connection failures return 503. Timeouts return 504. These upstream errors and upstream 429s preserve a positive numeric `Retry-After` if Gemini supplies one. Rejected requests or invalid generated responses can still return 502. The backend logs error codes and categories without prompts, provider response bodies or credentials. These application defaults do not determine Google's project quota. See [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).

The budgets run in memory and reset on a process restart. Run one replica with one Uvicorn worker for the configured service-wide budget to apply across Railway. Multiple replicas or workers need a shared limiter. This layer starts counting after Supabase verifies the token. Health, docs and Resend webhooks are outside these budgets.

From the repository root, run `python backend/stage_deployment.py` after placing the reviewed handoff ZIP in the ignored directory documented above. The script prints a fresh upload directory. It includes the backend, the pinned intelligence code and three verified model files. Upload that directory to the linked backend service with `railway up <directory> --path-as-root --no-gitignore`. The Docker image uses Python 3.12, verifies the model during build, and listens on Railway's assigned port. Railway checks `/health` before routing traffic.

Set the service variables in Railway before exposing the API over HTTPS. Supply the Supabase URL and keys for the demo project, Gemini key and model, and the frontend origin through `FRONTEND_URL`. Configure the two workspace UUID settings from the intelligence section for the approved demo workspace. Keep `SCHEDULER_ENABLED=false` and `EMAIL_TEST_MODE=true` for the API service. Configure `RESEND_WEBHOOK_SECRET` after registering the HTTPS endpoint. Use Railway's variable editor or `railway variable set NAME --stdin` for credentials. The upload directory contains code and model files only.

### Draft campaign emails

As an owner, select up to 25 email targets from GET `/api/v1/campaigns/{uid}/targets` with the same product and action. POST `/api/v1/campaigns/{uid}/draft-followups` with a JSON body of the form `{"target_uuids":["<target UUID>"]}`. The campaign must be APPROVED or ACTIVE. The server checks current consent, lifecycle and product before generating one shared draft using the campaign objective, allocation action and product knowledge. It never includes lead contacts in the brief.

The response contains `created` rows and `skipped_existing` target IDs. Any previous follow-up, including a cancelled one, counts as existing. Concurrent inserts may return 409. Refresh the queue before retrying. New test emails stay in PENDING_APPROVAL for individual review. No scheduling or sending occurs here. The audit entry is a separate database write.

The local Gemini configuration uses `gemini-3.1-flash-lite` with the Google GenAI SDK. Only send approved fictional material to the free tier. Do not include personal data or confidential information in prompts or uploaded documents.

To test as an owner, select a product from GET /api/v1/products and send POST /api/v1/content/generate with product_uuid, platform, content_type and objective. Each successful request saves a new draft. GET /api/v1/content/calendar returns the draft, quality_report and source_references. References identify retrieved context by document UUID, title, version and character offset. They do not prove that every generated claim is supported.

Retrieval splits documents into overlapping excerpts and ranks them using TF-IDF. For the current catalog, lines for unrelated products are excluded before ranking. No matches means generation uses only the supplied brand and product context. Always check claims manually before scheduling.

Owners can PATCH /api/v1/content/{uid} with title and content, using the calendar row's updated_at as the reviewed_at query parameter. Editing clears the schedule and returns the post to DRAFT. Scheduling rechecks pricing. Campaign-linked generation and scheduling require an APPROVED or ACTIVE campaign with an allocation for that product.

Follow-up scheduling and dispatch reject approvals that predate the latest consent decision. A failed eligibility lookup before contacting Resend can mark a job FAILED. Ambiguous provider responses including HTTP 408 and 409 retain the SENDING lock. Investigate before any manual retry. Audit and interaction write conflicts after dispatch surface as errors.

- Configure GEMINI_API_KEY and GEMINI_MODEL for generation. POST /api/v1/knowledge/upload accepts raw octet-stream bytes plus title and kind query parameters. Use approved, non-sensitive material only. The latest 20 ready documents feed TF-IDF retrieval. Email and phone redaction is best effort. Claim checks are heuristics and require human review.
- Owner review uses the draft's updated_at as reviewed_at. Edits invalidate approval. Schedule with a timezone-aware future instant. Social scheduling only stores calendar entries.
- Email dispatch is disabled by default. The API never starts the worker. The separate command `python -m app.followups` processes one batch of up to 25 due jobs. It requires SCHEDULER_ENABLED=true, EMAIL_TEST_MODE=true, RESEND_API_KEY, EMAIL_FROM and a single authorised TEST_EMAIL_RECIPIENT. It never addresses the lead. Only run after explicit approval to send test messages.
- Conditional updates claim scheduled jobs. The database prevents two simultaneous SENDING rows per lead. The worker checks approver membership, cooldown, consent and quality before sending. An ambiguous provider outcome stays SENDING for manual reconciliation. SENT means provider acceptance only.
- Reply classification is advisory. Record an observed OPT_OUT interaction to suppress marketing. The worker rechecks eligibility at dispatch.

### Recurring test-email worker

Start one dedicated process per authorised workspace. Use the same Python environment and PYTHONPATH as the API. The worker reads the persistent Supabase queue on startup and then polls every 30 seconds. Set SCHEDULER_POLL_SECONDS between 5 and 3600 to adjust the interval. The enabled flag belongs in the worker process. Starting the worker can immediately submit overdue approved emails to the configured test recipient.

```powershell
# From the repository root after setting up the intelligence runtime.
$env:PYTHONPATH = "$PWD/backend;$PWD/.venv"
$env:EMAIL_TEST_MODE = "true"
$env:SCHEDULER_ENABLED = "true"
$workspace = Read-Host "Authorised workspace UUID"
backend/generated/runtime312/Scripts/python.exe -m app.scheduler --business $workspace
```

Each pass reads up to 25 due test emails. A full page advances the cursor past contended rows. Ctrl+C or SIGTERM lets the current job finish before stopping. Restarting picks up overdue SCHEDULED rows. A changed approval, denied eligibility or active cooldown cancels the job. The worker logs errors per job and retries failed queue reads on the next poll. FAILED and SENDING rows require manual review and are excluded from automatic retries.

Owners can inspect GET `/api/v1/followups/queue-summary`. Scheduled counts include due jobs. The earliest scheduled timestamp may be overdue. The review list includes uncertain provider outcomes and claims open for at least 15 minutes. Check the provider dashboard before taking action on those IDs. The summary reflects persisted records, independent of worker uptime.

### Resend delivery notifications

1. Register the deployed HTTPS URL ending in `/api/v1/webhooks/resend` in Resend's Webhooks dashboard. Subscribe to `email.delivered`, `email.bounced` and `email.failed`.
2. Store the endpoint's signing secret as `RESEND_WEBHOOK_SECRET` in backend environment settings and restart FastAPI. The existing sending key serves a different purpose. Keep both secrets out of browser code and Git.
3. Inspect an authorised test message with GET `/api/v1/followups/{uid}/delivery` using the usual bearer token and workspace header. Resend's dashboard can replay an existing event. See [Resend webhooks](https://resend.com/docs/webhooks/introduction) and [signature verification](https://resend.com/docs/webhooks/verify-webhooks-requests).

The receiver checks the raw body, Svix ID, timestamp and signature with a five-minute tolerance. It matches the signed email ID to an accepted follow-up. For the first ten minutes an unmatched event receives HTTP 503 to allow retries while dispatch is being saved. Older unmatched events and unrelated types are acknowledged and ignored. A missing or invalid signing secret disables ingestion.

Each verified callback writes a SYSTEM audit entry with a deterministic UUID derived from the Svix ID. Replaying the same event returns success without another entry. The record stores the outcome and provider timestamp and omits recipient, subject and SMTP diagnostic text. Delivery history is newest first by provider time. Negative events win timestamp ties. A null delivery_status means there is no verified outcome. SENT records provider acceptance. DELIVERED indicates acceptance by the receiving mail server. Test outcomes stay outside campaign revenue, conversions and consent decisions.

### Resend incoming replies

Enable receiving on a dedicated Resend domain or use the Resend-provided inbox domain. Subscribe the existing signed webhook to `email.received`. Set these variables privately on the API service and restart it. Configure the same reply domain and token secret in the send worker.

| Setting | Purpose |
|---|---|
| `RESEND_REPLY_DOMAIN` | Receiving domain only, without a scheme or mailbox name |
| `RESEND_REPLY_TOKEN_SECRET` | Stable random secret of at least 32 bytes for signing each Reply-To address |
| `RESEND_INBOUND_API_KEY` | Resend credential with permission to read received email, held by the API only |

The existing `RESEND_WEBHOOK_SECRET` verifies the inbound callback. New follow-ups sent with reply routing configured include a signed Reply-To address bound to the follow-up and intended recipient. Existing messages sent without that address cannot be correlated by this integration. Keep the reply token secret stable while older replies need to be accepted. See [Resend receiving](https://resend.com/docs/dashboard/receiving/introduction) and [received email retrieval](https://resend.com/docs/api-reference/emails/retrieve-received-email).

Read classified replies from `GET /api/v1/leads/{uid}/interactions`. Each reply carries its linked follow-up, intent, origin and provider reference. Classification uses rules on the unquoted plain-text reply. HTML-only replies, text longer than 6,000 characters and ambiguous replies fall back to OTHER. The received-email API response has a 1 MiB processing limit. Email bodies, headers, subjects and attachments stay out of CRM records and Gemini. The worker sends only test emails in the current configuration, so their replies use TEST and cannot change consent.

For an observed reply, an explicit opt-out from the matching sender with Resend-reported DMARC pass saves an OPT_OUT interaction and clears marketing consent. An opt-out without DMARC pass is visible as a REPLY with OPT_OUT intent for manual review. Provider retries deduplicate by email ID and can resume a failed consent write. A newer consent decision supersedes a delayed reply. The send worker rechecks current consent before submitting any due job.

## Verification

On 14 December 2026, two approved test follow-ups were submitted to Resend's delivery and bounce simulators. The hosted webhook returned HTTP 200 for both callbacks. The authenticated delivery API returned DELIVERED and BOUNCED, and the audit log contained one entry per result. The provider failure path is exercised by the signed webhook tests.

On 14 December 2026 a Gemini draft using the AI/ML course sheet and catalog was reviewed, approved and scheduled in the demo workspace. A separate worker called `run_due` with both business_uuid and followup_uuid and enabled scheduling only within that process. It claimed one job in one attempt. Supabase stored SENT and a TEST interaction for provider acceptance. The Resend dashboard independently reported Delivered. No recurring dispatch is enabled. The sending-only credential uses the test sender and cannot read delivery status. Test email delivery does not count toward marketing outcomes.

Unit tests use isolated fixtures and mocked HTTP. Do not run the database test SQL on a populated project. The local database replay used temporary PGlite with stand-in Supabase roles. Separate authenticated checks on 14 December 2026 verified the hosted demo, cross-workspace denial, CSV preview, analytics, catalog upload and live Gemini draft generation through FastAPI. The intelligence tests replay the 500 fictional handoff cases and exercise scoring through allocation, drafting, approval, simulated provider acceptance and analytics. The handoff population is separate from the hosted demo.

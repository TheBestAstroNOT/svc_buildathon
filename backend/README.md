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
Open [Swagger](http://127.0.0.1:8000/docs) or [ReDoc](http://127.0.0.1:8000/redoc). Health is a liveness check only. The [OpenAPI snapshot](../contracts/openapi.json) documents requests. Most response shapes still need typed contracts.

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
An active demo owner was provisioned separately via Auth. Its local login
is in the ignored demo-owner.env file. Keep that file off shared drives
and out of version control. The fictional email cannot receive password resets.
The hosted catalog was added through the authenticated API, so its document
UUID differs from the deterministic replay. Both contain five documents.

Running `python -m app.demo` from backend generates ignored files under generated/. It never connects to Supabase. The SQL is a single transaction for a dedicated demo workspace after migrations 001–011. Do not run it twice. The dataset uses a fixed 14 December 2026 reference date. It has no Auth users, active jobs, fabricated provider successes, probabilities or SHAP values. The accompanying import.csv includes duplicates.

After review, an administrator can associate an existing test Auth user with the generated workspace by inserting the corresponding business_uuid and user_uuid into business_members with role OWNER. Check the exact UUIDs before doing so. Until that is done the workspace is hidden by RLS.

## Intelligence integration

No teammate implementation is bundled. Register synchronous callables on app.state.predictor and app.state.optimiser during startup after agreeing the contract. See [campaigns.py](app/campaigns.py). The predictor receives lead_uuid plus a features dictionary with all five fields, including nulls. Return the Prediction shape. Raise ValueError for unsupported input. The optimiser receives campaign and candidates containing lead_uuid, product_uuid, prediction and margin. Return the Plan shape. No raw contacts are needed. Missing adapters fail closed. Only model scores with current features are considered.

Campaign planning claims a DRAFT then writes allocations as a batch. These are separate REST operations. If the write fails, inspect PLANNED campaigns and the audit trail before retrying. Approval requires targets. Audit inserts are separate from data mutations. Add transactional database functions before relying on atomic multi-table writes.

## Content and delivery

The local Gemini configuration uses `gemini-3.1-flash-lite` with the Google GenAI SDK. Only send approved fictional material to the free tier. Do not include personal data or confidential information in prompts or uploaded documents.

To test as an owner, select a product from GET /api/v1/products and send POST /api/v1/content/generate with product_uuid, platform, content_type and objective. Each successful request saves a new draft. GET /api/v1/content/calendar returns the draft, quality_report and source_references. References identify retrieved context by document UUID, title, version and character offset. They do not prove that every generated claim is supported.

Retrieval splits documents into overlapping excerpts and ranks them using TF-IDF. For the current catalog, lines for unrelated products are excluded before ranking. No matches means generation uses only the supplied brand and product context. Always check claims manually before scheduling.

Owners can PATCH /api/v1/content/{uid} with title and content, using the calendar row's updated_at as the reviewed_at query parameter. Editing clears the schedule and returns the post to DRAFT. Scheduling rechecks pricing. Campaign-linked generation and scheduling require an APPROVED or ACTIVE campaign with an allocation for that product.

Follow-up scheduling and dispatch reject approvals that predate the latest consent decision. A failed eligibility lookup before contacting Resend can mark a job FAILED. Ambiguous provider responses including HTTP 408 and 409 retain the SENDING lock. Investigate before any manual retry. Audit and interaction write conflicts after dispatch surface as errors.

- Configure GEMINI_API_KEY and GEMINI_MODEL for generation. POST /api/v1/knowledge/upload accepts raw octet-stream bytes plus title and kind query parameters. Use approved, non-sensitive material only. The latest 20 ready documents feed TF-IDF retrieval. Email and phone redaction is best effort. Claim checks are heuristics and require human review.
- Owner review uses the draft's updated_at as reviewed_at. Edits invalidate approval. Schedule with a timezone-aware future instant. Social scheduling only stores calendar entries.
- Email dispatch is disabled by default. The API never starts the worker. The separate command `python -m app.followups` processes one batch of up to 25 due jobs. It requires SCHEDULER_ENABLED=true, EMAIL_TEST_MODE=true, RESEND_API_KEY, EMAIL_FROM and a single authorised TEST_EMAIL_RECIPIENT. It never addresses the lead. Only run after explicit approval to send test messages.
- Conditional updates claim scheduled jobs. The database prevents two simultaneous SENDING rows per lead. The worker checks approver membership, cooldown, consent and quality before sending. An ambiguous provider outcome stays SENDING for manual reconciliation. SENT means provider acceptance only. No delivery webhook, continuous timer or automatic retry is installed.
- Reply classification is advisory. Record an observed OPT_OUT interaction to suppress marketing. The worker rechecks eligibility at dispatch.

## Verification

On 14 December 2026 a Gemini draft using the AI/ML course sheet and catalog was reviewed, approved and scheduled in the demo workspace. A separate worker called `run_due` with both business_uuid and followup_uuid and enabled scheduling only within that process. It claimed one job in one attempt. Supabase stored SENT and a TEST interaction for provider acceptance. The Resend dashboard independently reported Delivered. No recurring dispatch is enabled. The sending-only credential uses the test sender and cannot read delivery status. Test email delivery does not count toward marketing outcomes.

Unit tests use isolated fixtures and mocked HTTP. Do not run the database test SQL on a populated project. The local database replay used temporary PGlite with stand-in Supabase roles. Separate authenticated checks on 14 December 2026 verified the hosted demo, cross-workspace denial, CSV preview, analytics, catalog upload and live Gemini draft generation through FastAPI. The intelligence adapters still require integration checks.

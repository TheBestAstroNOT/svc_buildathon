# GrowthPilot X backend handoff

Deployment and smoke checks verified on 14 December 2026. This handoff covers the backend for the fictional SkillForge Academy demo and the API Utkarsh can use to connect the frontend.

| Item | Value |
|---|---|
| API base URL | [GrowthPilot X on Railway](https://api-production-35a14b60.up.railway.app) |
| API documentation | [Swagger](https://api-production-35a14b60.up.railway.app/docs) · [OpenAPI JSON](https://api-production-35a14b60.up.railway.app/openapi.json) |
| Deployed code | `feature/backend` at `e163397` |
| Railway service | `growthpilot-x / api` |
| Railway release | [Deployment 69370c45](https://railway.com/project/62882daf-b535-495b-9ca5-bad8bdf4b5f1/service/d7d000c6-6a0d-403f-8645-aac8433145b3?id=69370c45-dd95-4882-a569-a8a3febdfff1) |
| Contract in Git | [OpenAPI JSON](../contracts/openapi.json) · 45 operations across 40 paths |

## Backend progress

| Area | What is available | Verification and limits |
|---|---|---|
| Supabase and workspace access | Versioned schema, demo seed generator, Auth verification and role-scoped workspace access | Eleven migrations are tracked. Hosted cross-workspace access was denied. Read [Supabase setup and migrations](../supabase/README.md). |
| CRM | Business profiles, products, leads, interaction history, CSV preview and confirmation | Preview checks invalid rows and possible duplicates. Confirm rechecks contacts. Missing ML inputs remain null. |
| Lead intelligence | CatBoost scoring, native SHAP, heuristic fallback, segmentation and Next Best Action | All 500 fictional reference cases in Ankush's handoff matched expected behavior. Model validation scope and prediction mode are returned. |
| Campaign planning | INR budget, OR-Tools allocations, risk estimates, plan recovery and owner approval | Retrying optimisation can resume a saved plan without rerunning the solver. Target writes and campaign finalisation are separate database requests. |
| Content and calendar | Gemini drafts grounded in workspace knowledge, copy checks, editing and calendar scheduling | Drafts expose quality flags and source references. The calendar stores schedules locally. |
| Follow-ups | Individual and campaign-batch drafts, owner approval, persisted schedules, cancellation and queue status | The separate polling worker rechecks consent, approval and cooldown before claiming a job. The deployed API leaves recurring sending disabled. |
| Resend delivery | Signed delivery, bounce and failure callbacks and per-follow-up delivery history | The delivery and bounce simulators produced verified live outcomes. The provider failure path passed signed-event tests. |
| Resend inbound replies | Signed reply routing, CRM classifications and consent handling for verified opt-outs | Two live test replies were recorded as QUESTION and OPT_OUT, with consent unchanged. The consent update and retry protection for observed replies were tested in isolation. |
| Analytics and protection | Funnel, sources, campaign performance, period comparisons, API limits and Gemini budgets | Demo, observed and test campaign outcomes use explicit origins. The live Gemini limit and CORS response headers were verified. |

## Frontend integration

1. Sign in with Supabase Auth using the project URL and publishable or anon key supplied through the team's secure channel. Use an Auth account with active membership in SkillForge Academy.
2. Send the Supabase access token as `Authorization: Bearer <access-token>`. Call `GET /api/v1/businesses` to discover the user's workspaces.
3. Use the selected `business_uuid` as the `X-Business-UUID` header on workspace requests. Use Swagger or the OpenAPI JSON for request and response types.
4. Develop from `http://localhost:3000`, the current allowed origin. When the frontend is deployed, give Ani the exact HTTPS origin to set in the Railway `FRONTEND_URL` variable.

Suggested integration order for Utkarsh.

| Screen | First API calls | Behavior to show |
|---|---|---|
| Dashboard | `GET /api/v1/analytics/dashboard?period=12m&origin=DEMO`, `GET /api/v1/analytics/campaigns?origin=DEMO` | Label the campaign figures as demo outcomes. `origin` filters recorded events, while workspace lead counts cover the current lead records. |
| Leads | `GET /api/v1/leads`, `GET /api/v1/leads/{uid}/interactions` | The leads response has `total` and `items`. Display missing features as unavailable. Show each interaction's origin and intent. |
| Scoring | `POST /api/v1/predictions/{uid}/score`, `GET /api/v1/predictions/{uid}/history` | Render probabilities only when present. Use the returned explanation scale for SHAP. Heuristic scores can have null probability and contributions. |
| Campaigns | `POST /api/v1/campaigns`, `POST /api/v1/campaigns/{uid}/optimise`, `GET /api/v1/campaigns/{uid}/targets` | Present assumptions and risk before owner approval. Keep expected contribution and estimated spend separate from recorded outcomes. |
| Content | `POST /api/v1/content/generate`, `GET /api/v1/content/calendar` | Surface quality flags and knowledge references. Editing a scheduled post returns it to draft status. |
| Follow-ups | `GET /api/v1/followups`, `GET /api/v1/followups/queue-summary`, `GET /api/v1/followups/{uid}/delivery` | Show the approval and dispatch states. `SENT` means provider acceptance. The separate delivery status may be null, DELIVERED, BOUNCED or FAILED. Queue summary requires owner access. |

For the owner demo, score consenting fictional leads, create and optimise a draft campaign, review the target allocation and call `POST /api/v1/campaigns/{uid}/approve`. Use `POST /api/v1/campaigns/{uid}/draft-followups` with selected matching target UUIDs. For an individual follow-up, pass the reviewed row's `updated_at` as the `reviewed_at` approval query parameter. Schedule with an ISO 8601 timestamp that includes a timezone. Use the existing delivery and reply history for a read-only demo.

The initial SkillForge seed contained 500 fictional leads, 1,500 interactions and six campaigns. The baseline demo outcome data had 428 contacted targets and 43 attributed conversions. Later verification added synthetic records. Query the API for current counts.

### Client error handling

| Status | Client behavior |
|---|---|
| `401` | Refresh the Supabase session or return to sign-in. |
| `403` | Show that the selected workspace or action requires different access. |
| `409` | Reload the affected record or allocation and show the current state before retry. |
| `422` | Display input errors. The error detail may be a message or a list of locations and types. |
| `429` | Pause generation and use `Retry-After` in seconds when it is available. |
| `502`, `503`, `504` | Show the provider failure and offer a deliberate retry. Gemini outages return `503` and timeouts return `504`. |

Provider `Retry-After` is forwarded when it contains a positive number of seconds. Each generation request makes at most one provider attempt. Preserve decimal strings in financial fields and nulls for unknown amounts or undefined rates.

## Verification and operating limits

- The live health endpoint was healthy and the OpenAPI document matched the committed contract. Of five parallel authenticated Gemini classification requests, four returned HTTP 200 and one returned HTTP 429 with `Retry-After: 60`. The local opt-out classification still returned HTTP 200 after the Gemini budget was exhausted.
- The live probe had no upstream failures. The 114-test backend suite passed, including simulated provider failures and timeouts, throttling, diagnostic privacy, and the updated response contract. Lint passed.
- The authenticated API returned the existing Resend delivery and both inbound test replies, `QUESTION` and `OPT_OUT`. Consent was still enabled. No new email was sent during this verification. Recurring sending is disabled and the worker supports test recipients only.
- The Gemini budget is process-local. The service-wide limit assumes one Railway replica and one Uvicorn worker. Counters reset on restart.

## Team ownership and remaining work

| Owner | Handoff |
|---|---|
| Utkarsh | Connect the frontend to the live API. Verify sign-in, workspace selection, and the dashboard through the browser. Share the deployed frontend origin with Ani. |
| Ani | Set the production CORS origin once known. Keep the Railway runtime and Resend webhook operational, and handle any demo access provisioning. Keep the scheduler test-only for the demo. |
| Ankush | Own the intelligence package and model handoff. Coordinate changes to feature meanings, model compatibility and optimiser contracts with Ani. |

The hosted backend is available for frontend integration. An authenticated browser walkthrough against Utkarsh's final deployed frontend is still pending. Longer-term backend work includes a database transaction for campaign finalisation and a shared rate limiter if Railway scales beyond one API process.

## Operations

- Use the [backend runbook](README.md) to prepare the Python 3.12 intelligence runtime, stage the Railway build and configure providers. The staging command packages the approved model and reviewed intelligence source separately from the Git branch.
- After a deploy, check `/health` and compare the live `/openapi.json` with the branch contract. Sign in as the demo owner and confirm the workspace, one read-only CRM or analytics call, and an advisory classification. A Resend test event can be replayed to verify the webhook without sending mail.
- If Gemini fails, check Railway logs for the status code and output type. The logs omit prompts, provider response bodies and credentials. The default budgets are 120 authenticated requests per user per minute and 4, 8 and 12 Gemini attempts per minute for the user, workspace and service respectively.

Keep the Supabase service-role key, Gemini key, Resend keys, webhook secret, reply-routing secret and model bundle out of Git. Store runtime credentials in Railway's private variables and share demo access through the team's approved channel.

Railway reports that it will stop reading the current `railway.toml` deployment configuration on 1 January 2027. Migrate those settings before a deployment after that cutoff. [Railway migration documentation](https://docs.railway.com/infrastructure-as-code#migrating-from-config-as-code)

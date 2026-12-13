# GrowthPilot X · Feature and database plan

Original discussion draft for PS-02, 13 December 2026. At planning time only business_profiles and the six-column leads table existed. See the [database log](../supabase/README.md) and [backend guide](../backend/README.md) for implemented features and verification results.

## What should the demo prove?

An operator imports SkillForge prospects, reviews a lead's score and explanation, creates a budgeted campaign, and reviews the allocation and grounded copy. A human approves a test email. The dashboard distinguishes the proposed spend, provider status and recorded business outcomes. The social planner shows drafts on a calendar. No external social publishing is required for this demo.

| User action | Reads | Writes | What counts as working |
|---|---|---|---|
| Import and manage leads | Products and existing contacts in this workspace | Leads, audit logs | Preview duplicates and errors before committing. Retain missing features as NULL and distinguish zero. |
| Explain a score | Lead features | Lead predictions | Display mode, model version, provenance and explanation scale. Unsupported inputs show an error unless the team approves a fallback. |
| Schedule follow-up | Lead, interactions, latest prediction | Follow-ups, interactions, audit logs | Edits invalidate approval. A revoked consent or cooldown blocks sending even after approval. |
| Generate content | Profile, product, knowledge documents | Content posts or follow-up drafts | Show sources, flag unsupported claims, keep blocked text out of the sending queue. |
| Plan social posts | Drafts by channel and date | Content posts | Reschedule a draft and see it on the calendar in the workspace time zone. |
| Generate a campaign | Eligible leads, predictions, products, budget | Campaigns, targets, posts, follow-ups | Preserve the optimiser's selections and estimates. Gemini only drafts copy for the chosen actions. |
| Review results | Leads, campaigns, interactions, targets and events | No dashboard-specific table | Separate estimates from recorded outcomes, show counts behind rates and exclude test sends from actual results. |

## Proposed schema

One row represents the unit in the second column. Use UUID primary keys, created_at, and updated_at on mutable records. Each child table carries business_uuid. Use a unique (business_uuid, parent_uuid) on referenced parents and composite foreign keys on children. Where a target and a lead are both referenced, validate the target belongs to that lead too. Store instants as timestamptz and money as numeric(14,2) in the workspace currency. Index common workspace filters and foreign keys.

| Table | One row per | Key fields and decisions |
|---|---|---|
| business_profiles | Workspace | Existing identity, brand, audience, objective and currency. Use Asia/Kolkata for the demo calendar. |
| products | Course | product_uuid, name, description, price, variable_cost, cost_basis, generated contribution_margin = price − variable_cost, is_active. Mark inferred costs as estimates. Exclude inactive offerings from new allocations. |
| leads | Prospect | Keep lead_uuid and all five existing features. Add nullable name, email, phone and product_uuid, required business_uuid, status, marketing_consent default false, consent source and timestamp. |
| interactions | Observed contact or activity | interaction_uuid, lead_uuid, optional followup_uuid, channel, direction, kind, occurred_at, summary, optional classified intent and source reference. A reply can be entered manually for the demo. |
| lead_predictions | Scoring attempt | prediction_uuid, lead_uuid, scored_at, feature snapshot, prediction mode, nullable conversion probability, priority score/category, model version, contributions, recommended action, explanation scale, validation domain, provenance and error. Keep history. |
| campaigns | Campaign plan | campaign_uuid, name, objective, budget, dates, status, optimiser version, assumptions and risk summary. Freeze the allocation once approved. Use a new campaign for a rerun in the MVP. |
| campaign_targets | Selected lead and action | target_uuid, campaign_uuid, lead_uuid, product_uuid, prediction_uuid if used, action, channel, estimated cost, margin snapshot and expected contribution when supplied. Reject duplicate selections for the same campaign, lead, product and action. |
| content_posts | Channel-specific content item | post_uuid, optional campaign_uuid and product_uuid, channel, format, copy, planned_at, status, sources and quality findings. Calendar and content assistant share these records. |
| followups | Outbound message and persistent job | followup_uuid, lead_uuid, optional target_uuid, channel, subject, body, sources, quality findings, status, scheduled_at, approver and approval time, claim time, attempts, idempotency key, provider ID, sent_at, test flag and failure reason. |
| campaign_events | Attributed outcome or cost | event_uuid, campaign_uuid, optional target_uuid and followup_uuid, event kind, occurred_at, amount, origin, external reference and deduplication key. Use one canonical event per conversion or cost. |
| knowledge_documents | Business source | document_uuid, title, source kind, extracted text, checksum, processing status and version. Retrieve only within the workspace. Cite document version and page or excerpt. |
| audit_logs | Important state change | audit_uuid, actor or system, action, entity type and UUID, time and minimal change summary. Append only. Avoid credentials and message bodies. |
| business_members | User in a workspace | membership_uuid, Supabase Auth user UUID, role, active status, unique business/user pair. Proposed roles are owner, editor and viewer. |

### Relationship overview

The diagram shows selected workspace links. Dotted arrows show retrieved sources. The SQL migrations will define the exact keys.

```mermaid
flowchart LR
  Auth[Supabase Auth] --> M[business_members]
  B[business_profiles] --> M
  B --> P[products]
  P --> L[leads]
  L --> I[interactions]
  L --> S[lead_predictions]
  L --> T[campaign_targets]
  S --> T
  P --> T
  C[campaigns] --> T
  C --> D[content_posts]
  C --> E[campaign_events]
  T --> E
  T --> F[followups]
  L --> F
  F --> I
  F --> E
  K[knowledge_documents] -. sources .-> D
  K -. sources .-> F
  B --> A[audit_logs]
```

## Rules that affect multiple features

- **CRM** — NEW → CONTACTED → QUALIFIED → NEGOTIATION → CONVERTED or LOST. Track inactivity from last activity. Preview exact normalized email/phone matches within the workspace and use fuzzy names only for review. Never auto-merge or restore consent on reimport. Preserve opt-outs. One product interest per lead is a proposal.
- **ML contract** — Pass lead_uuid and a features object containing lead_origin, lead_source, total_visits, total_time_spent_on_website and page_views_per_visit. Preserve the hosted float4/float8 types pending confirmation of units and fractions. Ankush owns preprocessing, scores, explanation semantics, eligibility assumptions, allocation and risk. Do not substitute Gemini estimates. Keep the demo dataset separate from training.
- **AI and retrieval** — Start with PyPDF and TF-IDF over workspace documents. Treat retrieved text as untrusted. Send minimal context to Gemini, validate structured output, and check factual claims against approved sources. Keep source references and validation results with each draft. No separate vector database.
- **Delivery** — DRAFT → PENDING_APPROVAL → APPROVED → SCHEDULED → SENDING → SENT or FAILED. Allow CANCELLED before sending. Claim due work atomically, serialize sends per lead, recheck consent, approved content, cooldown and the authorised test recipient immediately before dispatch. Keep scheduling disabled by default. Reconcile ambiguous provider responses before retries. SENT means provider acceptance. Only provider evidence supports delivery. A reply expressing opt-out suppresses pending sends.
- **Analytics** — Use leads for current funnel counts, interactions for activity, targets for forecasts and campaign_events for attributed costs and conversions. Classify event origins as observed, demo or test. Count distinct converted targets divided by distinct contacted targets for the same cohort, with no rate if the denominator is zero. Keep revenue separate from contribution. Show unknown costs as unavailable. Do not count both an interaction and its matching event as revenue.
- **Access** — Keep RLS enabled and API grants closed as each table is created. Verify Supabase Auth tokens and active membership in FastAPI. Proposed permissions allow viewers to read, editors to draft and owners to approve sends and manage members. Check business scope on every backend query, including service-role operations. Test denied access between two workspaces before enabling clients.

## Delivery order and review gates

| Step | Scope | Verification before moving on |
|---|---|---|
| 003 | Products | Exact margins for four courses, invalid business rejected, timestamps and grants |
| 004 | CRM leads | Backfill only with known ownership, then require business_uuid. Reject cross-business products. Test anonymous records and NULL inputs. |
| 005–006 | Interactions, then predictions | Validate timelines, feature snapshots, stale scores and unsupported predictions |
| 007 | Campaigns and targets | Reject mixed workspaces, wrong-lead predictions and duplicate allocations. Validate total allocation against budget in one transaction. |
| 008 | Content posts and follow-ups | Calendar filtering, approval reset, concurrent claims, opt-out, cooldown and test-only routing |
| 009 | Campaign events | Replay duplicate events, verify attribution and reconcile dashboard totals |
| 010 | Knowledge documents and audit logs | Workspace-only retrieval, source traceability and append-only audit access |
| 011 | Membership, policies and grants | Two-workspace access tests for all roles and backend paths |
| Seed | Deterministic SkillForge fixtures | 500 fictional leads, four products, 1,000–2,000 interactions, 5–10 campaigns, content, outcomes and follow-ups. Keep duplicate CSV rows in import fixtures. |
| FastAPI | Auth and database integration, then one workflow at a time | Connect real records to the demo, expose validated API contracts and smoke-test end to end |

Before a CLI push, reconcile the manually applied first migration with hosted history. Review each hosted change separately. No changes to the intelligence or frontend modules are implied by this proposal.

## SkillForge product assumptions

The demo supplies prices and estimated contribution margins per enrollment. Subtracting margin from price gives an implied variable cost. Mark these inputs as estimated. Never present the implied costs as accounting records.

| Course | Price (INR) | Implied variable cost (INR) | Estimated contribution (INR) |
|---|---:|---:|---:|
| Python & Data Analytics | 9,999 | 4,999 | 5,000 |
| AI/ML Professional | 24,999 | 12,999 | 12,000 |
| Full-Stack Development | 19,999 | 10,999 | 9,000 |
| Embedded Systems & IoT | 14,999 | 7,999 | 7,000 |

## Decisions to settle before the relevant migration

1. Can a lead express interest in multiple courses simultaneously? If yes, add lead_product_interests in 004.
2. Are margins derived from known costs or supplied as estimates? For SkillForge the supplied margins are assumptions. Label any inferred costs accordingly.
3. Can the optimiser select multiple actions for the same lead in a campaign? Agree on the allocation key, score units and attribution window with Ankush before 007.
4. Who may approve sends? Is email the only automated delivery channel? The proposed demo uses owner approval and test email only.
5. Confirm the dashboard metrics and calendar fields with Utkarsh before freezing the API contracts.

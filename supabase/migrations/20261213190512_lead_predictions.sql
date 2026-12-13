create table public.lead_predictions (
    prediction_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    lead_uuid uuid not null,
    scored_at timestamptz not null default now(),
    feature_snapshot jsonb not null check (jsonb_typeof(feature_snapshot) = 'object'),
    prediction_mode text not null check (prediction_mode in ('MODEL','HEURISTIC','VALIDATION_ERROR')),
    conversion_probability double precision check (conversion_probability between 0 and 1),
    priority_score double precision check (priority_score > '-Infinity' and priority_score < 'Infinity'),
    priority_category text,
    segment text,
    model_version text,
    feature_contributions jsonb,
    explanation_scale text,
    recommended_action jsonb,
    validation_domain text,
    provenance jsonb not null check (jsonb_typeof(provenance) = 'object'),
    error_message text,
    check (prediction_mode = 'MODEL' or (conversion_probability is null and feature_contributions is null)),
    check (prediction_mode <> 'MODEL' or nullif(btrim(model_version),'') is not null),
    check (feature_contributions is null or explanation_scale is not null),
    check (prediction_mode <> 'VALIDATION_ERROR' or error_message is not null),
    unique (business_uuid, lead_uuid, prediction_uuid),
    foreign key (business_uuid, lead_uuid) references public.leads(business_uuid, lead_uuid)
);

alter table public.lead_predictions enable row level security;
revoke all on public.lead_predictions from public, anon, authenticated, service_role;
create index predictions_latest on public.lead_predictions (business_uuid, lead_uuid, scored_at desc);

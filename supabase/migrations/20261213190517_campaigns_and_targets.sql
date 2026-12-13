create table public.campaigns (
    campaign_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    name text not null check (btrim(name) <> ''),
    objective text not null check (btrim(objective) <> ''),
    budget numeric(14,2) not null check (budget >= 0 and budget <> 'NaN'),
    starts_at timestamptz,
    ends_at timestamptz,
    status text not null default 'DRAFT'
        check (status in ('DRAFT','PLANNED','APPROVED','ACTIVE','PAUSED','COMPLETED','CANCELLED')),
    optimiser_version text,
    assumptions jsonb,
    risk_summary jsonb,
    check (ends_at > starts_at),
    unique (business_uuid, campaign_uuid)
);

alter table public.campaigns enable row level security;
revoke all on public.campaigns from public, anon, authenticated, service_role;
create trigger campaigns_updated_at before update on public.campaigns
for each row execute function public.set_updated_at();

create table public.campaign_targets (
    target_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    campaign_uuid uuid not null,
    lead_uuid uuid not null,
    product_uuid uuid not null,
    prediction_uuid uuid,
    action text not null check (btrim(action) <> ''),
    channel text not null check (btrim(channel) <> ''),
    estimated_cost numeric(14,2) not null check (estimated_cost >= 0 and estimated_cost <> 'NaN'),
    margin_snapshot numeric(15,2) not null check (margin_snapshot <> 'NaN'),
    expected_contribution numeric(15,2) check (expected_contribution <> 'NaN'),
    unique (business_uuid, campaign_uuid, lead_uuid, product_uuid, action),
    unique (business_uuid, lead_uuid, target_uuid),
    unique (business_uuid, campaign_uuid, target_uuid),
    foreign key (business_uuid, campaign_uuid) references public.campaigns(business_uuid, campaign_uuid),
    foreign key (business_uuid, lead_uuid) references public.leads(business_uuid, lead_uuid),
    foreign key (business_uuid, product_uuid) references public.products(business_uuid, product_uuid),
    foreign key (business_uuid, lead_uuid, prediction_uuid)
        references public.lead_predictions(business_uuid, lead_uuid, prediction_uuid)
);

alter table public.campaign_targets enable row level security;
revoke all on public.campaign_targets from public, anon, authenticated, service_role;
create index targets_product on public.campaign_targets (business_uuid, product_uuid);
create index targets_prediction on public.campaign_targets (business_uuid, lead_uuid, prediction_uuid);

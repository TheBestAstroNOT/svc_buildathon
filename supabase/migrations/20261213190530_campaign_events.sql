create table public.campaign_events (
    event_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    campaign_uuid uuid not null,
    target_uuid uuid,
    followup_uuid uuid,
    event_kind text not null check (event_kind in
        ('CONTACTED','DELIVERED','OPENED','CLICKED','REPLIED','CONVERTED','COST','BOUNCED','OPTED_OUT')),
    occurred_at timestamptz not null default now(),
    amount numeric(14,2) check (amount >= 0 and amount <> 'NaN'),
    origin text not null check (origin in ('OBSERVED','DEMO','TEST')),
    external_reference text,
    deduplication_key text not null check (btrim(deduplication_key) <> ''),
    unique (business_uuid, origin, deduplication_key),
    check (event_kind <> 'COST' or amount is not null),
    check (event_kind = 'COST' or target_uuid is not null),
    check (followup_uuid is null or target_uuid is not null),
    foreign key (business_uuid, campaign_uuid) references public.campaigns(business_uuid, campaign_uuid),
    foreign key (business_uuid, campaign_uuid, target_uuid)
        references public.campaign_targets(business_uuid, campaign_uuid, target_uuid),
    foreign key (business_uuid, target_uuid, followup_uuid)
        references public.followups(business_uuid, target_uuid, followup_uuid)
);

alter table public.campaign_events enable row level security;
revoke all on public.campaign_events from public, anon, authenticated, service_role;
create index events_timeline on public.campaign_events (business_uuid, campaign_uuid, origin, occurred_at);
create index events_followup on public.campaign_events (business_uuid, target_uuid, followup_uuid);

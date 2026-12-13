create table public.interactions (
    interaction_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    lead_uuid uuid not null,
    channel text not null check (btrim(channel) <> ''),
    direction text not null check (direction in ('INBOUND','OUTBOUND','INTERNAL')),
    kind text not null check (btrim(kind) <> ''),
    occurred_at timestamptz not null default now(),
    summary text,
    intent text,
    source_reference text,
    origin text not null check (origin in ('OBSERVED','DEMO','TEST')),
    foreign key (business_uuid, lead_uuid) references public.leads(business_uuid, lead_uuid)
);

alter table public.interactions enable row level security;
revoke all on public.interactions from public, anon, authenticated, service_role;
create index interactions_timeline on public.interactions (business_uuid, lead_uuid, occurred_at desc);

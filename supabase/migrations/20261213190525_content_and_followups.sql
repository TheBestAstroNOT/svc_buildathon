create table public.content_posts (
    post_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    campaign_uuid uuid,
    product_uuid uuid,
    platform text not null check (btrim(platform) <> ''),
    content_type text not null,
    title text,
    content text not null check (btrim(content) <> ''),
    hashtags text[],
    scheduled_at timestamptz,
    published_at timestamptz,
    status text not null default 'DRAFT' check (status in
        ('DRAFT','PENDING_APPROVAL','APPROVED','SCHEDULED','PUBLISHED','CANCELLED')),
    source_references jsonb not null default '[]' check (jsonb_typeof(source_references) = 'array'),
    quality_report jsonb,
    check (status <> 'SCHEDULED' or scheduled_at is not null),
    check (status <> 'PUBLISHED' or published_at is not null),
    foreign key (business_uuid, campaign_uuid) references public.campaigns(business_uuid, campaign_uuid),
    foreign key (business_uuid, product_uuid) references public.products(business_uuid, product_uuid)
);

alter table public.content_posts enable row level security;
revoke all on public.content_posts from public, anon, authenticated, service_role;
create trigger content_posts_updated_at before update on public.content_posts
for each row execute function public.set_updated_at();
create index posts_calendar on public.content_posts (business_uuid, scheduled_at);
create index posts_campaign on public.content_posts (business_uuid, campaign_uuid);
create index posts_product on public.content_posts (business_uuid, product_uuid);

create table public.followups (
    followup_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    lead_uuid uuid not null,
    target_uuid uuid,
    channel text not null default 'EMAIL' check (channel in ('EMAIL','SMS','WHATSAPP')),
    subject text,
    body text not null check (btrim(body) <> ''),
    source_references jsonb not null default '[]' check (jsonb_typeof(source_references) = 'array'),
    quality_report jsonb,
    status text not null default 'DRAFT' check (status in
        ('DRAFT','PENDING_APPROVAL','APPROVED','SCHEDULED','SENDING','SENT','FAILED','CANCELLED')),
    scheduled_at timestamptz,
    approved_by uuid,
    approved_at timestamptz,
    claimed_at timestamptz,
    attempts integer not null default 0 check (attempts >= 0),
    idempotency_key uuid not null default gen_random_uuid() unique,
    provider_message_id text unique,
    sent_at timestamptz,
    is_test boolean not null default true,
    failure_reason text,
    check ((approved_at is null) = (approved_by is null)),
    check (status not in ('APPROVED','SCHEDULED','SENDING','SENT') or approved_at is not null),
    check (status not in ('SCHEDULED','SENDING','SENT') or (scheduled_at is not null and channel = 'EMAIL')),
    check (status <> 'SENDING' or claimed_at is not null),
    check (status <> 'SENT' or (sent_at is not null and nullif(btrim(provider_message_id),'') is not null)),
    unique (business_uuid, lead_uuid, followup_uuid),
    unique (business_uuid, target_uuid, followup_uuid),
    foreign key (business_uuid, lead_uuid) references public.leads(business_uuid, lead_uuid),
    foreign key (business_uuid, lead_uuid, target_uuid)
        references public.campaign_targets(business_uuid, lead_uuid, target_uuid)
);

alter table public.followups enable row level security;
revoke all on public.followups from public, anon, authenticated, service_role;
create trigger followups_updated_at before update on public.followups
for each row execute function public.set_updated_at();
create index followups_due on public.followups (scheduled_at) where status = 'SCHEDULED';
create index followups_history on public.followups (business_uuid, lead_uuid, sent_at desc);
create unique index followups_one_sending on public.followups (business_uuid, lead_uuid)
    where status = 'SENDING';

create function public.invalidate_followup_approval() returns trigger
language plpgsql set search_path = pg_catalog as $$
begin
    if row(new.business_uuid,new.lead_uuid,new.target_uuid,new.channel,new.subject,new.body,new.is_test)
       is distinct from
       row(old.business_uuid,old.lead_uuid,old.target_uuid,old.channel,old.subject,old.body,old.is_test) then
        if old.status in ('SENDING','SENT') then
            raise exception 'Cannot change a dispatched message';
        end if;
        new.status := 'DRAFT';
        new.approved_by := null;
        new.approved_at := null;
        new.scheduled_at := null;
        new.quality_report := null;
    end if;
    return new;
end;
$$;
revoke execute on function public.invalidate_followup_approval() from public, anon, authenticated, service_role;
create trigger followups_review_edits before update on public.followups
for each row execute function public.invalidate_followup_approval();

alter table public.interactions
    add column followup_uuid uuid,
    add foreign key (business_uuid, lead_uuid, followup_uuid)
        references public.followups(business_uuid, lead_uuid, followup_uuid);

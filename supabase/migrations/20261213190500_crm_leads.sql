-- Never infer ownership. If populated, require a reviewed mapping before running.
do $$
begin
    if exists (select from public.leads) then
        raise exception 'Existing leads require a workspace backfill before migration 004';
    end if;
end $$;

alter table public.leads
    add column business_uuid uuid not null references public.business_profiles(business_uuid),
    add column product_uuid uuid,
    add column name text,
    add column email text,
    add column phone text,
    add column status text not null default 'NEW'
        check (status in ('NEW','CONTACTED','QUALIFIED','NEGOTIATION','CONVERTED','LOST')),
    add column marketing_consent boolean not null default false,
    add column consent_source text,
    add column consent_updated_at timestamptz,
    add column created_at timestamptz not null default now(),
    add column updated_at timestamptz not null default now(),
    add unique (business_uuid, lead_uuid),
    add foreign key (business_uuid, product_uuid) references public.products(business_uuid, product_uuid),
    add check (not marketing_consent or
        (nullif(btrim(consent_source),'') is not null and consent_updated_at is not null));

create index leads_product on public.leads (business_uuid, product_uuid);
create index leads_stage on public.leads (business_uuid, status, updated_at desc);
create index leads_email on public.leads (business_uuid, lower(btrim(email))) where email is not null;
create index leads_phone on public.leads (business_uuid, phone) where phone is not null;
create trigger leads_updated_at before update on public.leads
for each row execute function public.set_updated_at();

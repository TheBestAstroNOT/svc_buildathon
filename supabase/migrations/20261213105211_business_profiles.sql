-- Stop on an unexpected pre-existing table. No client access until membership policies.
create table public.business_profiles (
    business_uuid uuid primary key default gen_random_uuid(),
    name text not null check (btrim(name) <> ''),
    description text,
    industry text,
    website text,
    target_audience text,
    brand_voice text,
    business_objective text,
    currency text not null default 'INR' check (currency ~ '^[A-Z]{3}$'),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.business_profiles enable row level security;
revoke all on public.business_profiles from public, anon, authenticated, service_role;

create function public.set_updated_at() returns trigger
language plpgsql set search_path = pg_catalog as $$
begin
    new.updated_at := statement_timestamp();
    return new;
end;
$$;

revoke execute on function public.set_updated_at() from public, anon, authenticated, service_role;
create trigger business_profiles_updated_at before update on public.business_profiles
for each row execute function public.set_updated_at();

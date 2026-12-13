create table public.products (
    product_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    name text not null check (btrim(name) <> ''),
    description text,
    price numeric(14,2) not null check (price >= 0 and price <> 'NaN'),
    variable_cost numeric(14,2) not null check (variable_cost >= 0 and variable_cost <> 'NaN'),
    cost_basis text not null check (cost_basis in ('ESTIMATED','ACTUAL')),
    contribution_margin numeric(15,2) generated always as (price - variable_cost) stored,
    is_active boolean not null default true,
    unique (business_uuid, product_uuid)
);

alter table public.products enable row level security;
revoke all on public.products from public, anon, authenticated, service_role;
create trigger products_updated_at before update on public.products
for each row execute function public.set_updated_at();

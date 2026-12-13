-- Preserve hosted floating-point types until the ML contract is confirmed.
do $migration$
declare
    expected record;
    existing_default text;
begin
    create table if not exists public.leads (
        lead_uuid uuid primary key default gen_random_uuid(),
        lead_origin text,
        lead_source text,
        total_visits real,
        total_time_spent_on_website double precision,
        page_views_per_visit double precision
    );

    if exists (select from pg_attribute where attrelid = 'public.leads'::regclass
               and attname = 'lead_id' and not attisdropped) then
        -- PostgreSQL preserves the key, existing values and FK dependencies.
        -- If both names exist the rename fails and this block rolls back.
        alter table public.leads rename column lead_id to lead_uuid;
    end if;

    if not exists (select from pg_constraint where conrelid = 'public.leads'::regclass
                   and contype = 'p' and pg_get_constraintdef(oid) = 'PRIMARY KEY (lead_uuid)') then
        raise exception 'Review unexpected leads primary key';
    end if;

    if exists (
        select * from (values
            ('lead_uuid', 'uuid', 'NO'), ('lead_origin', 'text', 'YES'),
            ('lead_source', 'text', 'YES'), ('total_visits', 'float4', 'YES'),
            ('total_time_spent_on_website', 'float8', 'YES'),
            ('page_views_per_visit', 'float8', 'YES')
        ) as required
        except
        select column_name, udt_name, is_nullable from information_schema.columns
        where table_schema = 'public' and table_name = 'leads'
          and (column_name = 'lead_uuid' or column_default is null)
    ) then
        raise exception 'Review leads types, nullability and feature defaults';
    end if;

    select column_default into existing_default from information_schema.columns
    where table_schema = 'public' and table_name = 'leads' and column_name = 'lead_uuid';
    if existing_default is null then
        alter table public.leads alter column lead_uuid set default gen_random_uuid();
    elsif existing_default <> 'gen_random_uuid()' then
        raise exception 'Review unexpected lead_uuid default';
    end if;

    -- Let PostgreSQL normalize the expressions before comparing existing checks.
    create temporary table gp_expected_checks (
        total_visits real, total_time_spent_on_website float8, page_views_per_visit float8,
        constraint valid_total_visits check (total_visits >= 0::float8),
        constraint valid_time_spent check (total_time_spent_on_website >= 0::float8),
        constraint valid_page_views check (page_views_per_visit >= 0::float8
                                          and page_views_per_visit < 'Infinity'::float8),
        constraint finite_total_visits check (total_visits < 'Infinity'::real),
        constraint finite_time_spent check (total_time_spent_on_website < 'Infinity'::float8)
    ) on commit drop;

    for expected in
        select conname, pg_get_constraintdef(oid) as definition from pg_constraint
        where conrelid = 'pg_temp.gp_expected_checks'::regclass and contype = 'c'
    loop
        if exists (select from pg_constraint where conrelid = 'public.leads'::regclass
                   and conname = expected.conname
                   and pg_get_constraintdef(oid) <> expected.definition) then
            raise exception 'Review conflicting constraint %', expected.conname;
        end if;
        if not exists (select from pg_constraint where conrelid = 'public.leads'::regclass
                       and pg_get_constraintdef(oid) = expected.definition) then
            execute format('alter table public.leads add constraint %I %s',
                           expected.conname, expected.definition);
        end if;
    end loop;

    alter table public.leads enable row level security;
    revoke all on public.leads from public, anon, authenticated, service_role;
end
$migration$;

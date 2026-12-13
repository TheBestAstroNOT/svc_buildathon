create table public.knowledge_documents (
    document_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    title text not null check (btrim(title) <> ''),
    source_kind text not null check (source_kind in ('TEXT','PDF')),
    extracted_text text,
    checksum text not null check (btrim(checksum) <> ''),
    version integer not null default 1 check (version > 0),
    status text not null default 'PENDING' check (status in ('PENDING','READY','FAILED','ARCHIVED')),
    check (status <> 'READY' or nullif(btrim(extracted_text),'') is not null),
    unique (business_uuid, checksum, version)
);

alter table public.knowledge_documents enable row level security;
revoke all on public.knowledge_documents from public, anon, authenticated, service_role;
create trigger knowledge_documents_updated_at before update on public.knowledge_documents
for each row execute function public.set_updated_at();

create table public.audit_logs (
    audit_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    actor_uuid uuid,
    actor_type text not null check (actor_type in ('USER','SYSTEM')),
    action text not null check (btrim(action) <> ''),
    entity_type text not null,
    entity_uuid uuid not null,
    change_summary jsonb not null default '{}' check (jsonb_typeof(change_summary) = 'object'),
    check ((actor_type = 'USER') = (actor_uuid is not null))
);

alter table public.audit_logs enable row level security;
revoke all on public.audit_logs from public, anon, authenticated, service_role;
create index audit_history on public.audit_logs (business_uuid, entity_type, entity_uuid, created_at desc);

create table public.business_members (
    membership_uuid uuid primary key default gen_random_uuid(),
    business_uuid uuid not null references public.business_profiles(business_uuid),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    user_uuid uuid not null references auth.users(id),
    role text not null check (role in ('OWNER','EDITOR','VIEWER')),
    is_active boolean not null default true,
    unique (business_uuid, user_uuid)
);

alter table public.business_members enable row level security;
revoke all on public.business_members from public, anon, authenticated, service_role;
create trigger business_members_updated_at before update on public.business_members
for each row execute function public.set_updated_at();
create index membership_by_user on public.business_members (user_uuid, business_uuid);

alter table public.followups add foreign key (business_uuid, approved_by)
    references public.business_members (business_uuid, user_uuid);
create index followups_approver on public.followups (business_uuid, approved_by);
alter table public.audit_logs add foreign key (business_uuid, actor_uuid)
    references public.business_members (business_uuid, user_uuid);
create index audit_actor on public.audit_logs (business_uuid, actor_uuid);

-- No direct client writes. Membership bootstrap is an administrative operation.
grant select on public.business_members to authenticated;
create policy own_memberships on public.business_members for select to authenticated
    using (is_active and user_uuid = (select auth.uid()));

-- Active members can read workspace records. Raw knowledge and audit data are owner-only.
do $policies$
declare
    relation_name text;
begin
    foreach relation_name in array array[
        'business_profiles','products','leads','interactions','lead_predictions',
        'campaigns','campaign_targets','content_posts','followups','campaign_events',
        'knowledge_documents','audit_logs'
    ] loop
        execute format('grant select on public.%I to authenticated', relation_name);
        execute format($sql$
            create policy workspace_read on public.%I for select to authenticated
            using (business_uuid in (
                select m.business_uuid from public.business_members m
                where m.user_uuid = (select auth.uid()) and m.is_active
                and (%L not in ('knowledge_documents','audit_logs') or m.role = 'OWNER')
            ))
        $sql$, relation_name, relation_name);
    end loop;
end $policies$;

-- Backend only. The service role bypasses RLS. Scope and authorize each request in FastAPI.
grant select, insert, update on public.business_profiles, public.products, public.leads,
    public.campaigns, public.content_posts, public.followups, public.knowledge_documents,
    public.business_members to service_role;
grant select, insert on public.interactions, public.lead_predictions, public.campaign_targets,
    public.campaign_events, public.audit_logs to service_role;

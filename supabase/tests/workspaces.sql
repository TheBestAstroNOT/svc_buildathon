-- Disposable databases only. Requires an owner able to create Auth fixtures.
begin;
do $test$
declare
    a uuid;
    b uuid;
    u uuid := gen_random_uuid();
    p uuid;
    l uuid;
    other_lead uuid;
    score uuid;
    c uuid;
    t uuid;
    f uuid;
    margin numeric;
begin
    insert into auth.users (id) values (u);
    perform set_config('request.jwt.claim.sub', u::text, true);
    insert into public.business_profiles(name) values ('Alpha') returning business_uuid into a;
    insert into public.business_profiles(name) values ('Beta') returning business_uuid into b;
    insert into public.business_members(business_uuid,user_uuid,role,is_active)
        values (a,u,'VIEWER',true),(b,u,'OWNER',false);
    insert into public.products(business_uuid,name,price,variable_cost,cost_basis)
        values (a,'Course',9999,4999,'ESTIMATED') returning product_uuid,contribution_margin into p,margin;
    if margin is distinct from 5000 then raise exception 'Margin calculation failed'; end if;
    begin
        insert into public.leads(business_uuid,product_uuid) values (b,p);
        raise exception 'Cross-workspace product accepted';
    exception when foreign_key_violation then null; end;
    insert into public.leads(business_uuid,product_uuid) values (a,p) returning lead_uuid into l;
    insert into public.leads(business_uuid) values (a) returning lead_uuid into other_lead;
    insert into public.leads(business_uuid) values (b);
    insert into public.lead_predictions(business_uuid,lead_uuid,feature_snapshot,prediction_mode,model_version,provenance)
        values (a,l,'{}','MODEL','fixture','{}') returning prediction_uuid into score;
    insert into public.campaigns(business_uuid,name,objective,budget)
        values (a,'Test','Enrollments',100) returning campaign_uuid into c;
    begin
        insert into public.campaign_targets(business_uuid,campaign_uuid,lead_uuid,product_uuid,
            prediction_uuid,action,channel,estimated_cost,margin_snapshot)
        values (a,c,other_lead,p,score,'Intro','EMAIL',10,margin);
        raise exception 'Wrong lead prediction accepted';
    exception when foreign_key_violation then null; end;
    insert into public.campaign_targets(business_uuid,campaign_uuid,lead_uuid,product_uuid,
        prediction_uuid,action,channel,estimated_cost,margin_snapshot)
        values (a,c,l,p,score,'Intro','EMAIL',10,margin) returning target_uuid into t;
    insert into public.followups(business_uuid,lead_uuid,target_uuid,body)
        values (a,l,t,'Draft') returning followup_uuid into f;
    begin
        update public.followups set status='SCHEDULED',scheduled_at=now() where followup_uuid=f;
        raise exception 'Unapproved schedule accepted';
    exception when check_violation then null; end;
    update public.business_members set role='OWNER' where business_uuid=a and user_uuid=u;
    update public.followups set status='SCHEDULED',approved_by=u,approved_at=now(),scheduled_at=now()
        where followup_uuid=f;
    begin
        update public.followups set status='SENDING',claimed_at=now() where followup_uuid=f;
        insert into public.followups(business_uuid,lead_uuid,body,status,approved_by,approved_at,scheduled_at,claimed_at)
        values (a,l,'second','SENDING',u,now(),now(),now());
        raise exception 'Concurrent sends permitted';
    exception when unique_violation then null; end;
    begin
        update public.followups set status='SENT',sent_at=now() where followup_uuid=f;
        raise exception 'Missing provider ID accepted';
    exception when check_violation then null; end;
    begin
        update public.leads set marketing_consent=true where lead_uuid=l;
        raise exception 'Missing consent evidence accepted';
    exception when check_violation then null; end;
    update public.followups set body='Revised' where followup_uuid=f;
    if not exists (select from public.followups where followup_uuid=f and approved_by is null
                   and approved_at is null and scheduled_at is null and status='DRAFT') then
        raise exception 'Edited message retained approval';
    end if;
    update public.business_members set role='VIEWER' where business_uuid=a and user_uuid=u;
    insert into public.interactions(business_uuid,lead_uuid,channel,direction,kind,origin)
        values (a,l,'WEB','INBOUND','VISIT','TEST');
    insert into public.content_posts(business_uuid,campaign_uuid,product_uuid,platform,content_type,content)
        values (a,c,p,'LinkedIn','Post','Test');
    insert into public.campaign_events(business_uuid,campaign_uuid,target_uuid,event_kind,origin,deduplication_key,amount)
        values (a,c,t,'COST','TEST','one',5);
    begin
        insert into public.campaign_events(business_uuid,campaign_uuid,event_kind,origin,deduplication_key,amount)
            values (a,c,'COST','TEST','one',5);
        raise exception 'Duplicate event accepted';
    exception when unique_violation then null; end;
    insert into public.audit_logs(business_uuid,actor_type,action,entity_type,entity_uuid)
        values (a,'SYSTEM','CREATED','campaign',c);
    insert into public.knowledge_documents(business_uuid,title,source_kind,checksum)
        values (a,'Test document','TEXT','test');
end $test$;

set local role authenticated;
do $test$
begin
    if (select count(*) from public.business_profiles) <> 1
       or (select count(*) from public.business_members) <> 1
       or (select count(*) from public.leads) <> 2
       or exists (select from public.audit_logs)
       or exists (select from public.knowledge_documents) then
        raise exception 'Viewer isolation failed';
    end if;
end $test$;
reset role;
update public.business_members set role='OWNER' where user_uuid=auth.uid() and is_active;
set local role authenticated;
do $test$
begin
    if (select count(*) from public.audit_logs) <> 1
       or (select count(*) from public.knowledge_documents) <> 1 then
        raise exception 'Owner visibility failed';
    end if;
end $test$;
rollback;

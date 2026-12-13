-- Run only on a disposable migrated database as the owner.
begin;
do $test$
declare
    sample public.leads;
    profile public.business_profiles;
    feature text;
    bad text;
begin
    insert into public.business_profiles (name) values ('Test') returning * into profile;
    insert into public.leads (business_uuid) values (profile.business_uuid) returning * into sample;
    if sample.lead_uuid is null or sample.lead_origin is not null or sample.lead_source is not null
       or sample.total_visits is not null or sample.total_time_spent_on_website is not null
       or sample.page_views_per_visit is not null then
        raise exception 'Unexpected UUID or feature defaults';
    end if;
    insert into public.leads (business_uuid, total_visits, total_time_spent_on_website, page_views_per_visit)
        values (profile.business_uuid, 0, 0, 3.5);
    foreach feature in array array['total_visits','total_time_spent_on_website','page_views_per_visit'] loop
        foreach bad in array array['-1','Infinity','-Infinity','NaN'] loop
            begin
                execute format('insert into public.leads (business_uuid, %I) values ($1, %L)', feature, bad)
                    using profile.business_uuid;
                raise exception 'Accepted % for %', bad, feature;
            exception when check_violation then null;
            end;
        end loop;
    end loop;

    if profile.currency <> 'INR' or profile.business_uuid is null then
        raise exception 'Unexpected profile defaults';
    end if;
    update public.business_profiles set updated_at = '2000-01-01'
    where business_uuid = profile.business_uuid returning * into profile;
    if profile.updated_at <> statement_timestamp() then
        raise exception 'Timestamp trigger failed';
    end if;
end
$test$;
rollback;

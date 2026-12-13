-- Read-only. Run in the Supabase SQL Editor before and after migration.
select t.relname as table_name, t.relrowsecurity as rls,
       t.relacl as grants,
       (select array_agg(polname) from pg_policy where polrelid = t.oid) as policies,
       (select jsonb_agg(jsonb_build_object(
           'column', a.attname, 'type', format_type(a.atttypid, a.atttypmod),
           'nullable', not a.attnotnull, 'default', pg_get_expr(d.adbin, d.adrelid)
       ) order by a.attnum)
        from pg_attribute a left join pg_attrdef d
          on d.adrelid = a.attrelid and d.adnum = a.attnum
        where a.attrelid = t.oid and a.attnum > 0 and not a.attisdropped) as columns,
       (select jsonb_object_agg(conname, pg_get_constraintdef(oid))
        from pg_constraint where conrelid = t.oid) as constraints
from pg_class t
where t.relnamespace = 'public'::regnamespace and t.relkind in ('r','p')
order by t.relname;

-- Run separately for aggregate data checks. No contact details or IDs.
select count(*) as leads,
       count(*) filter (where total_visits < 0 or total_visits >= 'Infinity'::real
          or total_time_spent_on_website < 0 or total_time_spent_on_website >= 'Infinity'::float8
          or page_views_per_visit < 0 or page_views_per_visit >= 'Infinity'::float8) as invalid_rows,
       count(*) filter (where total_visits <> trunc(total_visits)) as fractional_visits,
       count(*) filter (where total_time_spent_on_website <> trunc(total_time_spent_on_website)) as fractional_time
from public.leads;

-- Analytics: a person's strongest and weakest sections for one test type (JEE, BPSC, SSC, RRB NTPC), from every
-- answer they have given, and a one-click 20-question practice set for a section.
--
-- A test type is a set of courses and a set of exams:
--   - a question tagged to a course node (questions.topic_id, or a book chapter linked to nodes) belongs to the node's
--     ancestor at the type's section depth: JEE's chapters (subject/group/chapter, depth 3), GS and aptitude topics
--     at depth 2 ("History · Modern");
--   - a previous-year question of one of the type's exams that only lives in its paper belongs to its paper section
--     (tags[1]: quant, reasoning, english, general-awareness), as SSC and RRB papers are tagged.
-- Questions that fit neither (untagged BPSC or JEE paper questions) don't count.

create or replace function public._analytics_type(p_type text, out courses text[], out depth int, out exams text[])
language sql
immutable
as $$
  select case p_type
           when 'jee' then '{jee}'::text[]
           when 'bpsc' then '{gs,current-affairs}'::text[]
           when 'ssc' then '{gs,aptitude}'::text[]
           when 'rrb' then '{gs,aptitude}'::text[]
         end,
         case p_type when 'jee' then 3 else 2 end,
         case p_type
           when 'ssc' then '{ssc-cgl,ssc-chsl}'::text[]
           when 'rrb' then '{rrb-ntpc-graduate,rrb-ntpc-ug}'::text[]
           else '{}'::text[]
         end
$$;

-- Every live question of a test type with its section. A section key is 't:<topic id>' or 'tag:<paper section>'.
create or replace function public._question_sections(p_type text)
returns table (question_id uuid, section_key text, section_name text, group_name text, subject_id uuid)
language sql
stable
security definer
set search_path = public
as $$
  with cfg as (select * from public._analytics_type(p_type)),
  node as (
    select t.id, anc.id as sec_id, anc.name as sec_name, top.name as group_name, t.subject_id
      from public.topics t
      cross join cfg
      join public.subjects s on s.id = t.subject_id and s.slug = any (cfg.courses)
      join public.topics anc on anc.subject_id = t.subject_id
       and anc.path = array_to_string((string_to_array(t.path, '/'))[1:cfg.depth], '/')
      join public.topics top on top.subject_id = t.subject_id and top.path = split_part(t.path, '/', 1)
  )
  select q.id, 't:' || n.sec_id, n.sec_name, n.group_name, n.subject_id
    from public.questions q
    join node n on n.id = q.topic_id
   where not q.retired
  union all
  (select distinct on (q.id) q.id, 't:' || n.sec_id, n.sec_name, n.group_name, n.subject_id
     from public.questions q
     join public.book_chapters ch on ch.id = q.chapter_id
     join public.books b on b.id = ch.book_id and b.published
     join public.chapter_topics ct on ct.chapter_id = ch.id
     join node n on n.id = ct.topic_id
    where not q.retired
    order by q.id, n.sec_id)
  union all
  select q.id, 'tag:' || q.tags[1],
         case q.tags[1]
           when 'quant' then 'Quantitative Aptitude'
           when 'general-awareness' then 'General Awareness'
           else initcap(replace(q.tags[1], '-', ' '))
         end,
         'Paper sections', null::uuid
    from public.questions q
    cross join cfg
    join public.tests t on t.id = q.paper_test_id and t.exam_slug = any (cfg.exams)
   where not q.retired and cardinality(q.tags) > 0
$$;

-- The caller's answers per section of a test type: every answer given in a submitted attempt, or checked in
-- practice, counts once. `available` is how many live questions the section has, for practice.
create or replace function public.my_section_stats(p_type text)
returns table (section_key text, section_name text, group_name text, answered int, correct int, available int)
language plpgsql
stable
security definer
set search_path = public
as $$
begin
  if auth.uid() is null then
    raise exception 'Sign in to see your analytics' using errcode = 'P0001';
  end if;
  if (select courses from public._analytics_type(p_type)) is null then
    raise exception 'Unknown test type' using errcode = 'P0001';
  end if;
  return query
  with secs as (select * from public._question_sections(p_type)),
  mine as (
    select aa.question_id, aa.is_correct
      from public.attempt_answers aa
      join public.attempts a on a.id = aa.attempt_id and a.user_id = auth.uid()
     where aa.selected_key is not null and (a.submitted_at is not null or aa.checked)
  ),
  per as (
    select s.section_key, count(*)::int as answered, count(*) filter (where m.is_correct)::int as correct
      from mine m
      join secs s on s.question_id = m.question_id
     group by s.section_key
  ),
  info as (
    select s.section_key, min(s.section_name) as section_name, min(s.group_name) as group_name, count(*)::int as available
      from secs s
     group by s.section_key
  )
  select p.section_key, i.section_name, i.group_name, p.answered, p.correct, i.available
    from per p
    join info i on i.section_key = p.section_key
   order by p.section_key;
end;
$$;

-- A practice set for one section, built in one step: questions the caller has never answered first, then ones they
-- got wrong, then the rest, at random within each; untimed, +1 / 0, named "Practice: <section>". Returns the test id.
create or replace function public.create_section_practice(p_type text, p_section text, p_count int default 20)
returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
  sec_name text;
  sec_subject uuid;
  new_id uuid;
begin
  if auth.uid() is null then
    raise exception 'Sign in to create a test' using errcode = 'P0001';
  end if;
  if (select courses from public._analytics_type(p_type)) is null then
    raise exception 'Unknown test type' using errcode = 'P0001';
  end if;
  if p_count is null or p_count < 5 or p_count > 50 then
    raise exception 'Choose between 5 and 50 questions' using errcode = 'P0001';
  end if;
  create temporary table sec_q on commit drop as
    select s.question_id, s.section_name, s.subject_id
      from public._question_sections(p_type) s
     where s.section_key = p_section;
  select min(section_name), (array_agg(subject_id) filter (where subject_id is not null))[1]
    into sec_name, sec_subject
    from sec_q;
  if sec_name is null then
    drop table sec_q;
    raise exception 'There are no questions in this section yet' using errcode = 'P0001';
  end if;

  insert into public.tests (title, kind, subject_id, created_by, duration_sec, marks_correct, marks_wrong, published, published_at)
  values (left('Practice: ' || sec_name, 200), 'custom', sec_subject, auth.uid(), null, 1, 0, true, now())
  returning id into new_id;

  insert into public.test_questions (test_id, question_id, position)
  select new_id, x.question_id, row_number() over (order by x.got_right, x.seen, x.r)
    from (
      select q.question_id,
             exists (select 1 from public.attempt_answers aa join public.attempts a on a.id = aa.attempt_id
                      where a.user_id = auth.uid() and aa.question_id = q.question_id and aa.is_correct) as got_right,
             exists (select 1 from public.attempt_answers aa join public.attempts a on a.id = aa.attempt_id
                      where a.user_id = auth.uid() and aa.question_id = q.question_id and aa.selected_key is not null) as seen,
             random() as r
        from (select distinct question_id from sec_q) q
       order by 2, 3, 4
       limit p_count
    ) x;

  drop table sec_q;
  return new_id;
end;
$$;

revoke execute on function public._analytics_type(text) from public, anon, authenticated;
revoke execute on function public._question_sections(text) from public, anon, authenticated;
revoke execute on function public.my_section_stats(text) from public, anon;
revoke execute on function public.create_section_practice(text, text, int) from public, anon;
grant execute on function public.my_section_stats(text) to authenticated, service_role;
grant execute on function public.create_section_practice(text, text, int) to authenticated, service_role;
grant execute on function public._analytics_type(text) to service_role;
grant execute on function public._question_sections(text) to service_role;

-- Analytics: per-section scores for one test type, and a one-click practice set for a section.
begin;
create extension if not exists pgtap with schema extensions;
select plan(9);

insert into public.allowed_emails (email) values ('anal1@test.dev'), ('anal2@test.dev');
insert into auth.users (id, email) values
  ('76666666-6666-6666-6666-666666666666', 'anal1@test.dev'),
  ('77777777-7777-7777-7777-777777777777', 'anal2@test.dev');

-- The JEE course may already hold content; the fixture adds its own subject → group → two chapters under it.
insert into public.subjects (slug, name) values ('jee', 'JEE Main') on conflict (slug) do nothing;
insert into public.topics (id, subject_id, slug, path, name, position, parent_id)
select v.id, s.id, v.slug, v.path, v.name, 1, v.parent
  from public.subjects s,
       (values ('d0000000-0000-0000-0000-0000000000a1'::uuid, 'zz-phys', 'zz-phys', 'ZZ Physics', null::uuid),
               ('d0000000-0000-0000-0000-0000000000a2'::uuid, 'zz-mech', 'zz-phys/zz-mech', 'ZZ Mechanics',
                'd0000000-0000-0000-0000-0000000000a1'::uuid)) as v(id, slug, path, name, parent)
 where s.slug = 'jee';
insert into public.topics (id, subject_id, slug, path, name, position, parent_id)
select v.id, s.id, v.slug, v.path, v.name, 1, 'd0000000-0000-0000-0000-0000000000a2'
  from public.subjects s,
       (values ('d0000000-0000-0000-0000-0000000000a3'::uuid, 'zz-kin', 'zz-phys/zz-mech/zz-kin', 'Strong Chapter'),
               ('d0000000-0000-0000-0000-0000000000a4'::uuid, 'zz-rot', 'zz-phys/zz-mech/zz-rot', 'Weak Chapter')) as v(id, slug, path, name)
 where s.slug = 'jee';

-- Six questions in each chapter.
insert into public.questions (id, slug, topic_id, stem_md, options, correct_key, explanation_md)
select ('e0000000-0000-0000-0000-0000000000' || c || i)::uuid, 'zz-an-' || c || i, t, 'Q',
       '[{"key":"A","text_md":"a"},{"key":"B","text_md":"b"}]', 'A', 'x'
  from (values ('a', 'd0000000-0000-0000-0000-0000000000a3'::uuid), ('b', 'd0000000-0000-0000-0000-0000000000a4'::uuid)) as v(c, t),
       generate_series(1, 6) as i;

-- One submitted attempt by the first person: five right in the strong chapter, one right and four wrong in the weak one.
insert into public.tests (id, title, kind, created_by) values
  ('f0000000-0000-0000-0000-0000000000a1', 'Fixture', 'custom', '76666666-6666-6666-6666-666666666666');
insert into public.test_questions (test_id, question_id, position)
select 'f0000000-0000-0000-0000-0000000000a1', q.id, row_number() over (order by q.slug)
  from public.questions q where q.slug like 'zz-an-%' and right(q.slug, 1) <> '6';
insert into public.attempts (id, user_id, test_id, mode, submitted_at) values
  ('f1000000-0000-0000-0000-0000000000a1', '76666666-6666-6666-6666-666666666666', 'f0000000-0000-0000-0000-0000000000a1',
   'practice', now());
insert into public.attempt_answers (attempt_id, question_id, selected_key, is_correct)
select 'f1000000-0000-0000-0000-0000000000a1', q.id,
       case when q.slug like 'zz-an-a%' or q.slug = 'zz-an-b1' then 'A' else 'B' end,
       q.slug like 'zz-an-a%' or q.slug = 'zz-an-b1'
  from public.questions q where q.slug like 'zz-an-%' and right(q.slug, 1) <> '6';

create temporary table ids (name text primary key, id uuid);
grant all on ids to authenticated;
set local role authenticated;
set local request.jwt.claims to '{"sub":"76666666-6666-6666-6666-666666666666","role":"authenticated"}';

select results_eq(
  $$select section_name, answered, correct, available from public.my_section_stats('jee')
     where section_key in ('t:d0000000-0000-0000-0000-0000000000a3', 't:d0000000-0000-0000-0000-0000000000a4')
     order by section_name$$,
  $$values ('Strong Chapter', 5, 5, 6), ('Weak Chapter', 5, 1, 6)$$,
  'answers count per JEE chapter, with each chapter''s question count');
select is((select group_name from public.my_section_stats('jee') where section_key = 't:d0000000-0000-0000-0000-0000000000a4'),
  'ZZ Physics', 'a section carries its subject');
select is((select count(*) from public.my_section_stats('bpsc')
            where section_key like 't:d0000000-0000-0000-0000-0000000000a%'), 0::bigint,
  'JEE chapters are not BPSC sections');
select throws_ok($$select * from public.my_section_stats('nope')$$, 'P0001', 'Unknown test type', 'an unknown type is refused');

insert into ids values ('p', public.create_section_practice('jee', 't:d0000000-0000-0000-0000-0000000000a4', 5));
select is((select title from public.tests where id = (select id from ids where name = 'p')), 'Practice: Weak Chapter',
  'the practice set is named after its section');
select is((select count(*) from public.test_questions where test_id = (select id from ids where name = 'p')), 5::bigint,
  'it takes the number of questions asked for');
select is((select q.slug from public.test_questions tq join public.questions q on q.id = tq.question_id
            where tq.test_id = (select id from ids where name = 'p') and tq.position = 1), 'zz-an-b6',
  'a question never answered comes first');
select ok(not exists (select 1 from public.test_questions tq join public.questions q on q.id = tq.question_id
                       where tq.test_id = (select id from ids where name = 'p') and q.slug = 'zz-an-b1'),
  'the one answered right is left for last (out of a 5-question set of 6)');

set local request.jwt.claims to '{"sub":"77777777-7777-7777-7777-777777777777","role":"authenticated"}';
select is((select count(*) from public.my_section_stats('jee')), 0::bigint, 'another person sees only their own answers');

select * from finish();
rollback;

-- The test builder also takes syllabus nodes (topic_ids), for courses whose practice questions live in the tree
-- rather than in book chapters (e.g. JEE: subject → chapter group → chapter).
begin;
create extension if not exists pgtap with schema extensions;
select plan(8);

insert into public.allowed_emails (email) values ('builtt@test.dev');
insert into auth.users (id, email) values ('75555555-5555-5555-5555-555555555555', 'builtt@test.dev');

insert into public.subjects (id, slug, name) values ('a0000000-0000-0000-0000-0000000000e1', 'zz-built-topics', 'Built topics');
insert into public.topics (id, subject_id, slug, path, name, position, parent_id) values
  ('b0000000-0000-0000-0000-0000000000e1', 'a0000000-0000-0000-0000-0000000000e1', 'physics', 'physics', 'Physics', 1, null),
  ('b0000000-0000-0000-0000-0000000000e2', 'a0000000-0000-0000-0000-0000000000e1', 'mechanics', 'physics/mechanics', 'Mechanics', 1,
   'b0000000-0000-0000-0000-0000000000e1'),
  ('b0000000-0000-0000-0000-0000000000e3', 'a0000000-0000-0000-0000-0000000000e1', 'optics', 'physics/optics', 'Optics', 2,
   'b0000000-0000-0000-0000-0000000000e1');
insert into public.books (id, topic_id, slug, title, published) values
  ('c1000000-0000-0000-0000-0000000000e1', 'b0000000-0000-0000-0000-0000000000e1', 'book-t', 'Book T', true);
insert into public.book_chapters (id, book_id, slug, number, title, gist_md) values
  ('c2000000-0000-0000-0000-0000000000e1', 'c1000000-0000-0000-0000-0000000000e1', 'ch', 1, 'Ch', 'x');
-- 8 practice questions on Mechanics (one retired), 4 on Optics, 2 in the book chapter
insert into public.questions (slug, topic_id, chapter_id, stem_md, options, correct_key, explanation_md, retired)
select 'zz-bt-' || c || '-' || i, t, ch, 'Q', '[{"key":"A","text_md":"a"},{"key":"B","text_md":"b"}]', 'A', 'x', c = 'mech' and i = 8
  from (values ('mech', 'b0000000-0000-0000-0000-0000000000e2'::uuid, null::uuid, 8),
               ('opt', 'b0000000-0000-0000-0000-0000000000e3'::uuid, null::uuid, 4),
               ('ch', null::uuid, 'c2000000-0000-0000-0000-0000000000e1'::uuid, 2)) as v(c, t, ch, n),
       generate_series(1, v.n) as i;

create temporary table ids (name text primary key, id uuid);
grant all on ids to authenticated;
set local role authenticated;
set local request.jwt.claims to '{"sub":"75555555-5555-5555-5555-555555555555","role":"authenticated"}';

insert into ids values ('topic', public.create_built_test('[{"topic_ids":["b0000000-0000-0000-0000-0000000000e2"]}]', 10));
select is((select count(*) from public.test_questions where test_id = (select id from ids where name = 'topic')), 7::bigint,
  'a section of one syllabus node takes its live practice questions');
select is((select title from public.tests where id = (select id from ids where name = 'topic')), 'My test: Mechanics',
  'an unnamed test is named after its nodes');
select is((select subject_id from public.tests where id = (select id from ids where name = 'topic')),
  'a0000000-0000-0000-0000-0000000000e1'::uuid, 'the test belongs to the node''s course');

insert into ids values ('split', public.create_built_test(
  '[{"topic_ids":["b0000000-0000-0000-0000-0000000000e2"]},{"topic_ids":["b0000000-0000-0000-0000-0000000000e3"]}]', 8));
select is((select count(*) from public.test_questions tq join public.questions q on q.id = tq.question_id
            where tq.test_id = (select id from ids where name = 'split') and q.topic_id = 'b0000000-0000-0000-0000-0000000000e3'),
          4::bigint, 'node sections share the count evenly');

insert into ids values ('mixed', public.create_built_test(
  '[{"topic_ids":["b0000000-0000-0000-0000-0000000000e3"],"chapter_ids":["c2000000-0000-0000-0000-0000000000e1"]}]', 10));
select is((select count(*) from public.test_questions where test_id = (select id from ids where name = 'mixed')), 6::bigint,
  'one section can mix nodes and book chapters');
select is((select title from public.tests where id = (select id from ids where name = 'mixed')), 'My test: Book T, Optics',
  'the name lists the books and nodes');

-- The builder lists each node with its own questions; a parent with none of its own has nothing to give.
select throws_ok($$select public.create_built_test('[{"topic_ids":["b0000000-0000-0000-0000-0000000000e1"]}]', 5)$$, 'P0001',
  'There are no questions in these topics yet', 'a node gives only its own questions, not its children''s');

select throws_ok($$select public.create_built_test('[{"topic_ids":[],"chapter_ids":[]}]', 10)$$, 'P0001',
  'Pick at least one topic in every section', 'every section still needs a pick');

select * from finish();
rollback;

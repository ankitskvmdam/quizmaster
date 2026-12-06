-- Numerical questions: no options, a canonical number as the answer, marked like any other question.
begin;
create extension if not exists pgtap with schema extensions;
select plan(7);

insert into public.allowed_emails (email) values ('numeric@test.dev');
insert into auth.users (id, email) values ('76666666-6666-6666-6666-666666666666', 'numeric@test.dev');

insert into public.subjects (id, slug, name) values ('a0000000-0000-0000-0000-0000000000d1', 'zz-numeric', 'Numeric');
insert into public.topics (id, subject_id, slug, path, name, position) values
  ('b0000000-0000-0000-0000-0000000000d1', 'a0000000-0000-0000-0000-0000000000d1', 'n', 'n', 'N', 1);
insert into public.questions (id, slug, topic_id, stem_md, options, correct_key, explanation_md) values
  ('d0000000-0000-0000-0000-0000000000d1', 'zz-num-1', 'b0000000-0000-0000-0000-0000000000d1', 'Q1', '[]', '500', 'x'),
  ('d0000000-0000-0000-0000-0000000000d2', 'zz-num-2', 'b0000000-0000-0000-0000-0000000000d1', 'Q2', '[]', '0.25', 'x'),
  ('d0000000-0000-0000-0000-0000000000d3', 'zz-num-3', 'b0000000-0000-0000-0000-0000000000d1', 'Q3',
   '[{"key":"A","text_md":"a"},{"key":"B","text_md":"b"}]', 'A', 'x');
insert into public.tests (id, slug, title, kind, subject_id, duration_sec, marks_correct, marks_wrong, published, published_at) values
  ('e0000000-0000-0000-0000-0000000000d1', 'zz-num-test', 'Numeric test', 'pyq', 'a0000000-0000-0000-0000-0000000000d1', 600, 4, -1, true, now());
insert into public.test_questions (test_id, question_id, position) values
  ('e0000000-0000-0000-0000-0000000000d1', 'd0000000-0000-0000-0000-0000000000d1', 1),
  ('e0000000-0000-0000-0000-0000000000d1', 'd0000000-0000-0000-0000-0000000000d2', 2),
  ('e0000000-0000-0000-0000-0000000000d1', 'd0000000-0000-0000-0000-0000000000d3', 3);

create temporary table ids (name text primary key, id uuid);
grant all on ids to authenticated;
set local role authenticated;
set local request.jwt.claims to '{"sub":"76666666-6666-6666-6666-666666666666","role":"authenticated"}';

insert into ids values ('practice', public.start_attempt('e0000000-0000-0000-0000-0000000000d1', 'practice'));
select is((public.save_answer((select id from ids where name = 'practice'), 'd0000000-0000-0000-0000-0000000000d1', '500') ->> 'is_correct'),
  'true', 'the right number is marked correct');
select is((public.save_answer((select id from ids where name = 'practice'), 'd0000000-0000-0000-0000-0000000000d2', '0.2') ->> 'correct_key'),
  '0.25', 'a wrong number is shown the right one');
select throws_ok(format('select public.save_answer(%L, %L, %L)', (select id from ids where name = 'practice'),
  'd0000000-0000-0000-0000-0000000000d2', '0.250'), 'P0001', 'Enter a number', 'a number not in canonical form is refused');
select throws_ok(format('select public.save_answer(%L, %L, %L)', (select id from ids where name = 'practice'),
  'd0000000-0000-0000-0000-0000000000d2', 'abc'), 'P0001', 'Enter a number', 'text is refused on a numerical question');
select throws_ok(format('select public.save_answer(%L, %L, %L)', (select id from ids where name = 'practice'),
  'd0000000-0000-0000-0000-0000000000d3', '500'), 'P0001', 'Not an option for this question', 'an option question still takes only its keys');

insert into ids values ('timed', public.start_attempt('e0000000-0000-0000-0000-0000000000d1', 'timed'));
select public.save_answer((select id from ids where name = 'timed'), 'd0000000-0000-0000-0000-0000000000d1', '500');
select public.save_answer((select id from ids where name = 'timed'), 'd0000000-0000-0000-0000-0000000000d2', '7');
select public.save_answer((select id from ids where name = 'timed'), 'd0000000-0000-0000-0000-0000000000d3', 'A');
select public.submit_attempt((select id from ids where name = 'timed'));
select is((select score from public.attempts where id = (select id from ids where name = 'timed')), 7::numeric,
  'scoring counts numerical answers: +4 +4 for right, -1 for wrong');
select is((select n_correct || '/' || n_wrong from public.attempts where id = (select id from ids where name = 'timed')), '2/1',
  'right and wrong numerical answers are counted');

select * from finish();
rollback;

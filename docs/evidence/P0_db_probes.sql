\set ON_ERROR_STOP 0
\pset footer off
\set A '''aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1'''
\set B '''bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2'''
insert into auth.users(id,email) values (:A,'a@example.test'),(:B,'b@example.test');
\echo '### RLS flags (rls=t expected on all 12; forced=f means table owner / bypassrls roles skip RLS)'
select relname, relrowsecurity as rls, relforcerowsecurity as forced from pg_class where relnamespace='public'::regnamespace and relkind='r' order by 1;
\echo '### Policy inventory (cmd per table)'
select tablename, cmd, count(*) from pg_policies where schemaname='public' group by 1,2 order by 1,2;
\echo '### seed owner A'
insert into candidate_profiles(id,owner_id,profile_version) values ('11111111-1111-4111-8111-111111111111',:A,1);
insert into job_sources(id,owner_id,provider,site_token) values ('22222222-2222-4222-8222-222222222222',:A,'fixture','synthetic');
insert into jobs(id,owner_id,source_id,external_job_id,canonical_key,employer,title,original_url) values ('33333333-3333-4333-8333-333333333333',:A,'22222222-2222-4222-8222-222222222222','fixture-001','fixture:example-001','Example Labs','AI Strategy Intern','https://example.org/careers/example-001');
insert into jobs(id,owner_id,source_id,external_job_id,canonical_key,employer,title,original_url) values ('33333333-3333-4333-8333-333333333334',:A,'22222222-2222-4222-8222-222222222222','fixture-003','fixture:example-003','Example Product','Innovation Intern','https://example.org/careers/example-003');
insert into resume_versions(id,owner_id,job_id,profile_id,version,template_id,pdf_storage_key,cv_sha256,qa_status) values ('44444444-4444-4444-8444-444444444444',:A,'33333333-3333-4333-8333-333333333333','11111111-1111-4111-8111-111111111111',1,'ats-v1','tailored-resumes/opaque-1.pdf',repeat('a',64),'passed');
insert into application_packages(id,owner_id,job_id,resume_version_id,answers_sha256,package_sha256,status,version) values ('55555555-5555-4555-8555-555555555555',:A,'33333333-3333-4333-8333-333333333333','44444444-4444-4444-8444-444444444444',repeat('b',64),repeat('c',64),'awaiting_approval',1);
\echo '### [EXPECT FAIL = GOOD] cross-owner FK: owner B fact -> owner A profile'
insert into evidence_facts(owner_id,profile_id,category,claim,source_ref) values (:B,'11111111-1111-4111-8111-111111111111','skill','x','cv:skills');
\echo '### [EXPECT FAIL = GOOD] approved_by must equal owner_id'
insert into approvals(owner_id,package_id,decision,package_sha256,answers_sha256,cv_sha256,approved_by,explicit_consent) values (:A,'55555555-5555-4555-8555-555555555555','approved',repeat('c',64),repeat('b',64),repeat('a',64),:B,true);
\echo '### [EXPECT FAIL = GOOD] approved requires explicit_consent'
insert into approvals(owner_id,package_id,decision,package_sha256,answers_sha256,cv_sha256,approved_by,explicit_consent) values (:A,'55555555-5555-4555-8555-555555555555','approved',repeat('c',64),repeat('b',64),repeat('a',64),:A,false);
\echo '### [OK] valid approval'
insert into approvals(id,owner_id,package_id,decision,package_sha256,answers_sha256,cv_sha256,approved_by,explicit_consent,consent_text) values ('66666666-6666-4666-8666-666666666666',:A,'55555555-5555-4555-8555-555555555555','approved',repeat('c',64),repeat('b',64),repeat('a',64),:A,true,'I approve this exact package');
\echo '### [EXPECT SUCCESS = GAP G-A1] approvals row is UPDATEable by service role (no immutability trigger)'
update approvals set decision='rejected' where id='66666666-6666-4666-8666-666666666666';
update approvals set decision='approved' where id='66666666-6666-4666-8666-666666666666';
\echo '### [EXPECT SUCCESS = GAP G-A2] approval hashes need not match the package hashes'
insert into approvals(owner_id,package_id,decision,package_sha256,answers_sha256,cv_sha256,approved_by,explicit_consent) values (:A,'55555555-5555-4555-8555-555555555555','approved',repeat('f',64),repeat('f',64),repeat('f',64),:A,true);
\echo '### [EXPECT SUCCESS = GAP G-A3] approval accepted for a package still in draft'
insert into application_packages(id,owner_id,job_id,resume_version_id,answers_sha256,package_sha256,status,version) values ('77777777-7777-4777-8777-777777777777',:A,'33333333-3333-4333-8333-333333333333','44444444-4444-4444-8444-444444444444',repeat('b',64),repeat('e',64),'draft',2);
insert into approvals(id,owner_id,package_id,decision,package_sha256,answers_sha256,cv_sha256,approved_by,explicit_consent) values ('99999999-9999-4999-8999-999999999999',:A,'77777777-7777-4777-8777-777777777777','rejected',repeat('e',64),repeat('b',64),repeat('a',64),:A,false);
\echo '### [EXPECT SUCCESS = GAP G-P1] approved package hashes mutable after approval'
update application_packages set status='approved' where id='55555555-5555-4555-8555-555555555555';
update application_packages set answers_sha256=repeat('d',64) where id='55555555-5555-4555-8555-555555555555';
update application_packages set answers_sha256=repeat('b',64) where id='55555555-5555-4555-8555-555555555555';
\echo '### [EXPECT SUCCESS = GAP G-R1] resume_versions passes QA with non-hex cv_sha256'
insert into resume_versions(owner_id,job_id,profile_id,version,template_id,pdf_storage_key,cv_sha256,qa_status) values (:A,'33333333-3333-4333-8333-333333333333','11111111-1111-4111-8111-111111111111',2,'ats-v1','k','not-a-hash','passed');
\echo '### [EXPECT FAIL = GOOD] applied without confirmation evidence'
insert into applications(owner_id,job_id,package_id,approval_id,state) values (:A,'33333333-3333-4333-8333-333333333333','55555555-5555-4555-8555-555555555555','66666666-6666-4666-8666-666666666666','applied');
\echo '### [EXPECT FAIL = GOOD] approved state without approval_id'
insert into applications(owner_id,job_id,package_id,state) values (:A,'33333333-3333-4333-8333-333333333333','55555555-5555-4555-8555-555555555555','approved');
\echo '### [EXPECT SUCCESS = GAP G-S1] approved application with approval_id but NULL package_id'
insert into applications(id,owner_id,job_id,approval_id,state) values ('88888888-8888-4888-8888-888888888888',:A,'33333333-3333-4333-8333-333333333333','66666666-6666-4666-8666-666666666666','approved');
\echo '### [EXPECT SUCCESS = GAP G-S2] application.approval_id can point at a REJECTED approval of a DIFFERENT package'
update applications set approval_id='99999999-9999-4999-8999-999999999999', package_id='55555555-5555-4555-8555-555555555555' where id='88888888-8888-4888-8888-888888888888';
update applications set approval_id='66666666-6666-4666-8666-666666666666' where id='88888888-8888-4888-8888-888888888888';
\echo '### [EXPECT SUCCESS = GAP G-S3] arbitrary state jumps with no transition guard (needs_verification -> approved)'
update applications set state='needs_verification' where id='88888888-8888-4888-8888-888888888888';
update applications set state='approved' where id='88888888-8888-4888-8888-888888888888';
\echo '### [EXPECT FAIL = GOOD] duplicate attempt_key per owner'
update applications set attempt_key='att-1' where id='88888888-8888-4888-8888-888888888888';
insert into applications(owner_id,job_id,state,attempt_key) values (:A,'33333333-3333-4333-8333-333333333334','discovered','att-1');
\echo '### [EXPECT FAIL = DESIGN NOTE G-S4] unique(owner_id,job_id) is one-EVER not one-ACTIVE: no new application after withdrawn'
update applications set state='withdrawn' where id='88888888-8888-4888-8888-888888888888';
insert into applications(owner_id,job_id,state) values (:A,'33333333-3333-4333-8333-333333333333','discovered');
\echo '### [EXPECT FAIL = GOOD] non-https original_url'
insert into jobs(owner_id,source_id,external_job_id,canonical_key,employer,title,original_url) values (:A,'22222222-2222-4222-8222-222222222222','x','fixture:x','E','T','http://example.org/x');
\echo '### [EXPECT SUCCESS = GAP G-L1] audit_events mutable/deletable by service role (no append-only trigger)'
insert into audit_events(owner_id,actor,event_type,entity_type) values (:A,'system','probe','probe');
update audit_events set event_type='tampered' where event_type='probe';
delete from audit_events where event_type='tampered';
\echo '### RLS as authenticated role'
set role authenticated;
select set_config('request.jwt.claim.sub','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1',false) as jwt_sub_A;
select (select count(*) from candidate_profiles) as a_profiles, (select count(*) from approvals) as a_approvals, (select count(*) from applications) as a_apps;
select set_config('request.jwt.claim.sub','bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2',false) as jwt_sub_B;
select (select count(*) from candidate_profiles) as b_sees_profiles, (select count(*) from approvals) as b_sees_approvals, (select count(*) from jobs) as b_sees_jobs;
\echo '### [EXPECT FAIL = GOOD] B inserts profile with owner A'
insert into candidate_profiles(owner_id,profile_version) values ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1',1);
\echo '### [EXPECT FAIL = GOOD] authenticated owner A cannot insert its own approval row (no insert policy)'
select set_config('request.jwt.claim.sub','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1',false) as jwt_sub_A;
insert into approvals(owner_id,package_id,decision,package_sha256,answers_sha256,cv_sha256,approved_by,explicit_consent) values ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1','55555555-5555-4555-8555-555555555555','approved',repeat('c',64),repeat('b',64),repeat('a',64),'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1',true);
\echo '### [EXPECT 0 rows = GOOD] authenticated cannot force state=applied or delete audit'
update applications set state='applied' where owner_id='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1';
delete from audit_events;
\echo '### [EXPECT SUCCESS = GAP G-RL1] authenticated owner may UPDATE any column of job_sources / candidate_profiles directly (enable source, set work_auth_status) with no server validation'
update job_sources set enabled=true, provider='lever' where owner_id='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1';
update candidate_profiles set work_auth_status='owner_confirmed' where owner_id='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1';
\echo '### [EXPECT 0 rows = GOOD] no DELETE policy for authenticated'
delete from candidate_profiles;
reset role;
\echo '### anon role (Supabase default grants simulated): expect 0 rows'
set role anon; select count(*) as anon_sees_jobs from jobs; reset role;
\echo '### service_role (bypassrls) sees everything: expected; worker must self-scope by owner_id'
set role service_role; select count(*) as service_sees_profiles from candidate_profiles; reset role;

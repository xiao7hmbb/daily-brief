import test from 'node:test';
import assert from 'node:assert/strict';
import {dispatchIfNeeded,dispatchTest,TEST_CRON,TEST_SLOTS} from './worker.mjs';
const now=new Date('2026-12-06T00:35:00Z');
const env={GITHUB_ACTIONS_TOKEN:'test-only'};
const res=(data,status=200)=>new Response(status===204?null:JSON.stringify(data),{status});
function mock(runs,jobs=[],status=204){
 const calls=[];
 return {calls,request:async(url,init)=>{
  calls.push({url,method:init.method,body:init.body});
  if(url.endsWith('/dispatches'))return res({},status);
  if(url.includes('/jobs?'))return res({jobs,total_count:jobs.length});
  return res({workflow_runs:runs,total_count:runs.length});
 }};
}
const success={id:1,status:'completed',conclusion:'success',run_started_at:'2026-12-06T00:16:00Z'};
const job=name=>({name,conclusion:'success',started_at:'2026-12-06T00:16:00Z'});
test('before cutoff does not call GitHub',async()=>{const m=mock([]);assert.equal((await dispatchIfNeeded(env,new Date('2026-12-06T00:14:59Z'),m.request)).status,'before_cutoff');assert.equal(m.calls.length,0)});
test('active run suppresses dispatch',async()=>{const m=mock([{id:2,status:'queued'}]);assert.equal((await dispatchIfNeeded(env,now,m.request)).status,'active_run');assert.equal(m.calls.length,1)});
test('successful build and deploy suppress dispatch',async()=>{const m=mock([success],[job('build'),job('deploy')]);assert.equal((await dispatchIfNeeded(env,now,m.request)).status,'already_published');assert.equal(m.calls.length,2)});
test('gate-only success does not suppress dispatch',async()=>{const m=mock([success],[job('gate')]);assert.equal((await dispatchIfNeeded(env,now,m.request)).status,'dispatch_accepted');assert.deepEqual(JSON.parse(m.calls.at(-1).body),{ref:'main',inputs:{external_scheduler:true}})});
test('missing run dispatches',async()=>{const m=mock([]);assert.equal((await dispatchIfNeeded(env,now,m.request)).status,'dispatch_accepted')});
test('failed API request is not reported as successful',async()=>{const m=mock([],[],403);await assert.rejects(dispatchIfNeeded(env,now,m.request),/HTTP 403/)});
test('missing secret fails closed',async()=>{await assert.rejects(dispatchIfNeeded({},now),/Missing/)});

test('all six exact test slots force publication even on a published day',async()=>{
 for(const slot of TEST_SLOTS){
  const m=mock([success],[job('build'),job('deploy')]);
  const controller={cron:TEST_CRON,scheduledTime:Date.parse(slot)};
  assert.equal((await dispatchTest(controller,env,new Date(slot),m.request)).status,'test_dispatch_accepted');
  assert.deepEqual(JSON.parse(m.calls.at(-1).body),{ref:'main',inputs:{external_scheduler:false,scheduler_test_slot:slot}});
 }
});
test('unlisted or next-year slots never dispatch',async()=>{
 const m=mock([]);
 for(const slot of ['2026-12-06T05:08:00Z','2027-12-06T05:58:00Z']){
  assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:Date.parse(slot)},env,new Date(slot),m.request)).status,'not_a_test_slot');
 }
 assert.equal(m.calls.length,0);
});
test('late test delivery expires',async()=>{
 const slot=[...TEST_SLOTS][0];const m=mock([]);
 assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:Date.parse(slot)},env,new Date(Date.parse(slot)+31*60000),m.request)).status,'expired_test_slot');
 assert.equal(m.calls.length,0);
});
test('a recorded test run is not dispatched again',async()=>{
 const slot=[...TEST_SLOTS][0];const m=mock([{display_title:'Cloudflare test '+slot}]);
 assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:Date.parse(slot)},env,new Date(slot),m.request)).status,'test_already_dispatched');
 assert.equal(m.calls.length,1);
});

test('real Cloudflare event 14:18:42 matches 14:18 test slot in seconds and milliseconds',async()=>{
 for(const scheduledTime of [1796537922,1796537922000]){
  const m=mock([]);
  const result=await dispatchTest({cron:TEST_CRON,scheduledTime},env,new Date('2026-12-06T06:18:43.101Z'),m.request);
  assert.equal(result.status,'test_dispatch_accepted');
  assert.equal(result.slot,'2026-12-06T06:18:00.000Z');
  assert.equal(JSON.parse(m.calls.at(-1).body).inputs.scheduler_test_slot,result.slot);
 }
});
test('non-test minute remains rejected even with seconds',async()=>{
 const m=mock([]);
 const result=await dispatchTest({cron:TEST_CRON,scheduledTime:Date.parse('2026-12-06T05:08:42Z')},env,new Date('2026-12-06T05:08:43Z'),m.request);
 assert.equal(result.status,'not_a_test_slot');
 assert.equal(m.calls.length,0);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {dispatchIfNeeded,dispatchTest,TEST_CRON,TEST_START,TEST_END} from './worker.mjs';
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


test('each ten-minute slot forces publication even on a published day',async()=>{
 for(let time=TEST_START;time<TEST_END;time+=600000){
  const m=mock([success],[job('build'),job('deploy')]);
  const slot=new Date(time).toISOString();
  assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:time},env,new Date(time+42000),m.request)).status,'test_dispatch_accepted');
  assert.deepEqual(JSON.parse(m.calls.at(-1).body),{ref:'main',inputs:{external_scheduler:false,scheduler_test_slot:slot}});
 }
});
test('seconds and milliseconds normalize to the same slot',async()=>{
 for(const time of [1796540442,1796540442000]){
  const m=mock([]);
  const result=await dispatchTest({cron:TEST_CRON,scheduledTime:time},env,new Date(time<1e12?time*1000+1000:time+1000),m.request);
  assert.equal(result.status,'test_dispatch_accepted');
  assert.equal(result.slot,'2026-12-06T07:00:00.000Z');
 }
});
test('outside window and next year do not dispatch',async()=>{
 const m=mock([]);
 for(const time of [TEST_START-60000,TEST_END,Date.parse('2027-12-06T07:00:00Z')]){
  assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:time},env,new Date(time),m.request)).status,'not_a_test_slot');
 }
 assert.equal(m.calls.length,0);
});
test('late test delivery expires',async()=>{
 const m=mock([]);
 assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:TEST_START},env,new Date(TEST_START+31*60000),m.request)).status,'expired_test_slot');
 assert.equal(m.calls.length,0);
});
test('a recorded test run is not dispatched again',async()=>{
 const slot=new Date(TEST_START).toISOString();const m=mock([{display_title:'Cloudflare test '+slot}]);
 assert.equal((await dispatchTest({cron:TEST_CRON,scheduledTime:TEST_START},env,new Date(TEST_START),m.request)).status,'test_already_dispatched');
 assert.equal(m.calls.length,1);
});

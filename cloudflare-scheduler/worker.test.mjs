import test from 'node:test';
import assert from 'node:assert/strict';
import {dispatchIfNeeded} from './worker.mjs';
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

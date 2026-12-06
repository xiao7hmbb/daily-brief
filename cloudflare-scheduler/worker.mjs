// Independent Cloudflare Cron trigger. No public HTTP dispatch route.
const BASE = 'https://api.github.com/repos/xiao7hmbb/daily-brief';
const WORKFLOW = '/actions/workflows/daily.yml';
const ACTIVE = new Set(['queued','in_progress','requested','waiting','pending']);
export async function dispatchIfNeeded(env, now = new Date(), request = fetch) {
  if (!env.GITHUB_ACTIONS_TOKEN) throw new Error('Missing GITHUB_ACTIONS_TOKEN secret');
  const local = new Date(now.getTime() + 8 * 3600000);
  const cutoff = Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate(), 0, 15);
  if (now.getTime() < cutoff) return {status:'before_cutoff'};
  const headers = {
    'Authorization': 'Bearer ' + env.GITHUB_ACTIONS_TOKEN,
    'Accept': 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'DailyBrief-Cloudflare-Scheduler'
  };
  async function api(path, init = {}) {
    const response = await request(BASE + path, {...init, headers:{...headers,...init.headers}});
    if (!response.ok) throw new Error('GitHub API HTTP ' + response.status + ' at ' + path.split('?')[0]);
    return response;
  }
  // Include yesterday's runs to detect delayed or re-run executions.
  const since = new Date(cutoff - 86400000).toISOString();
  const query = new URLSearchParams({branch:'main',created:'>='+since,per_page:'100'});
  const result = await (await api(WORKFLOW+'/runs?'+query)).json();
  if (!Array.isArray(result.workflow_runs) || result.total_count > 100) throw new Error('Incomplete run listing');
  for (const run of result.workflow_runs) {
    if (ACTIVE.has(run.status)) return {status:'active_run',run_id:run.id};
  }
  for (const run of result.workflow_runs) {
    if (run.conclusion !== 'success' || Date.parse(run.run_started_at) < cutoff || !Number.isFinite(Date.parse(run.run_started_at))) continue;
    if (!Number.isSafeInteger(run.id)) throw new Error('Invalid run ID');
    const jobs = await (await api('/actions/runs/'+run.id+'/jobs?per_page=100')).json();
    if (!Array.isArray(jobs.jobs) || jobs.total_count > 100) throw new Error('Incomplete jobs listing');
    const successful = new Set(jobs.jobs.filter(j=>j.conclusion==='success'&&Date.parse(j.started_at)>=cutoff).map(j=>j.name));
    if (successful.has('build') && successful.has('deploy')) return {status:'already_published',run_id:run.id};
  }
  const response = await api(WORKFLOW+'/dispatches',{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ref:'main',inputs:{external_scheduler:true}})
  });
  // GitHub may return 204 or a run reference on newer API versions.
  return {status:'dispatch_accepted',http_status:response.status};
}
// Temporary publication tests every ten minutes, only on Dec 6 Taipei time.
export const DAILY_CRON = '15 0 * * *';
export const TEST_CRON = '*/10 7-15 6 12 *';
export const TEST_START = Date.parse('2026-12-06T07:00:00Z');
export const TEST_END = Date.parse('2026-12-06T16:00:00Z');
// Runtime timestamps can include seconds of scheduler delivery delay.
// The observability event uses Unix seconds; the JS controller normally uses milliseconds.
export function scheduledMillis(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) throw new Error('Invalid scheduledTime');
  return n < 1e12 ? n * 1000 : n;
}
export async function dispatchTest(controller, env, now = new Date(), request = fetch) {
  const eventMillis = scheduledMillis(controller.scheduledTime);
  const slotMillis = Math.floor(eventMillis / 600000) * 600000;
  const slot = new Date(slotMillis).toISOString();
  if (controller.cron !== TEST_CRON || eventMillis < TEST_START || eventMillis >= TEST_END) return {status:'not_a_test_slot',slot,event_time:new Date(eventMillis).toISOString()};
  if (now.getTime() < slotMillis || now.getTime() - slotMillis > 30 * 60000 || now.getTime() >= TEST_END) return {status:'expired_test_slot',slot};
  if (!env.GITHUB_ACTIONS_TOKEN) throw new Error('Missing GITHUB_ACTIONS_TOKEN secret');
  const headers = {'Authorization':'Bearer '+env.GITHUB_ACTIONS_TOKEN,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'DailyBrief-Cloudflare-Scheduler'};
  const query = new URLSearchParams({branch:'main',created:'>='+slot.slice(0,10)+'T00:00:00Z',per_page:'100'});
  const listing = await request(BASE+WORKFLOW+'/runs?'+query,{headers});
  if (!listing.ok) throw new Error('GitHub test listing HTTP '+listing.status);
  const data = await listing.json();
  if (!Array.isArray(data.workflow_runs) || data.total_count > 100) throw new Error('Incomplete test listing');
  if (data.workflow_runs.some(r=>r.display_title==='Cloudflare test '+slot)) return {status:'test_already_dispatched',slot};
  const response = await request(BASE+WORKFLOW+'/dispatches',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({ref:'main',inputs:{external_scheduler:false,scheduler_test_slot:slot}})});
  if (!response.ok) throw new Error('GitHub test dispatch HTTP '+response.status);
  return {status:'test_dispatch_accepted',slot,http_status:response.status};
}
export default {
  async scheduled(controller,env,ctx) {
    const context = {cron:controller.cron,scheduled_at:new Date(scheduledMillis(controller.scheduledTime)).toISOString()};
    try {
      const result = controller.cron === TEST_CRON
        ? await dispatchTest(controller,env,new Date())
        : controller.cron === DAILY_CRON
          ? await dispatchIfNeeded(env,new Date())
          : {status:'unknown_cron_ignored'};
      console.log(JSON.stringify({...context,...result}));
    } catch (error) {
      console.error(JSON.stringify({...context,status:'error',error:String(error.message || error)}));
      throw error;
    }
  }
};

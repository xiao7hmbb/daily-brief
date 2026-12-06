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
// One-off publication tests, keyed by the actual scheduled instant, not the yearless cron.
export const TEST_CRON = '8,18,28,38,48,58 5-7 6 12 *';
export const TEST_SLOTS = new Set(["2026-12-06T05:58:00.000Z","2026-12-06T06:08:00.000Z","2026-12-06T06:18:00.000Z","2026-12-06T06:28:00.000Z","2026-12-06T06:38:00.000Z","2026-12-06T07:48:00.000Z"]);
// Runtime timestamps can include seconds of scheduler delivery delay.
// The observability event uses Unix seconds; the JS controller normally uses milliseconds.
export function scheduledMillis(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) throw new Error('Invalid scheduledTime');
  return n < 1e12 ? n * 1000 : n;
}
export async function dispatchTest(controller, env, now = new Date(), request = fetch) {
  const eventMillis = scheduledMillis(controller.scheduledTime);
  const slotMillis = Math.floor(eventMillis / 60000) * 60000;
  const slot = new Date(slotMillis).toISOString();
  if (controller.cron !== TEST_CRON || !TEST_SLOTS.has(slot)) return {status:'not_a_test_slot',slot,event_time:new Date(eventMillis).toISOString()};
  if (now.getTime() < slotMillis || now.getTime() - slotMillis > 30 * 60000 || now.toISOString().slice(0,10) !== slot.slice(0,10)) return {status:'expired_test_slot',slot};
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
    const result = controller.cron === TEST_CRON ? await dispatchTest(controller,env,new Date()) : await dispatchIfNeeded(env,new Date());
    console.log(JSON.stringify({cron:controller.cron,scheduled_at:new Date(scheduledMillis(controller.scheduledTime)).toISOString(),...result}));
  }
};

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
export default {
  async scheduled(controller,env,ctx) {
    const result = await dispatchIfNeeded(env,new Date());
    console.log(JSON.stringify({cron:controller.cron,scheduled_at:new Date(controller.scheduledTime).toISOString(),...result}));
  }
};

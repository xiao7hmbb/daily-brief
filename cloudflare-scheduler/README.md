# Independent Daily Brief scheduler (Cloudflare Workers)

This is a deployment-ready fallback, not an already deployed Worker. No credentials are stored in Git.
Cron is UTC; daily slots correspond to 08:15, 08:35, 09:05 and 10:35 in Taipei.
The Worker checks the main workflow's active runs and successful build+deploy jobs, then dispatches only if needed. GitHub's serialized gate also deduplicates external requests, so native schedules and manual updates remain available. No public HTTP dispatch endpoint is provided.

## Deploy
1. Create a GitHub fine-grained PAT restricted to xiao7hmbb/daily-brief, Actions read/write (metadata read is automatic). Choose an expiration and plan renewal.
2. Create/sign in to a Cloudflare account, enable Workers Free.
3. In a trusted terminal, from this directory, run:
   `node --test worker.test.mjs`
   `npx wrangler login`
   `npx wrangler deploy`
   `npx wrangler secret put GITHUB_ACTIONS_TOKEN`
4. Verify Cron Triggers and Worker Logs in Cloudflare, and workflow_dispatch runs and build/deploy success in GitHub. A dispatch accepted response is not proof of publication.
5. To stop external scheduling, remove Cron Triggers from Cloudflare or deploy with an empty cron list. Native GitHub schedules stay in place.
Never commit a token or paste it into chat. If deploying through a connected Git repository, set the root directory to cloudflare-scheduler and configure the runtime secret in the Cloudflare dashboard.

References: https://developers.cloudflare.com/workers/configuration/cron-triggers/ ; https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event

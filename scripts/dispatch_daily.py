"""Dispatch and verify the Daily Brief workflow for an exact main revision."""
import argparse
import json
import re
import subprocess
import time

REPO = 'xiao7hmbb/daily-brief'
WORKFLOW = f'repos/{REPO}/actions/workflows/daily.yml'


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True).strip()


def runs(revision):
    data = json.loads(gh('api', f'{WORKFLOW}/runs?head_sha={revision}&event=workflow_dispatch'))
    return [run for run in data['workflow_runs'] if run['head_branch']=='main' and run['head_sha']==revision]


def dispatch(revision):
    existing = runs(revision)
    if existing:
        return existing[0]
    main = gh('api', f'repos/{REPO}/branches/main', '--jq', '.commit.sha')
    if main != revision:
        raise SystemExit('Main changed since the input was verified; dispatch was skipped.')
    error = None
    try:
        gh('api', '--method', 'POST', WORKFLOW+'/dispatches', '-f', 'ref=main', '-f', 'inputs[external_scheduler]=true')
    except subprocess.CalledProcessError as exc:
        error = exc
    for _ in range(10):
        matches = runs(revision)
        if matches:
            return matches[0]
        time.sleep(4)
    raise SystemExit('No matching run could be confirmed; reconcile GitHub runs before retrying.') from error


def verify(run):
    info = json.loads(gh('run', 'view', str(run['id']), '--repo', REPO, '--json', 'status,conclusion,url,jobs'))
    if info['status']!='completed':
        subprocess.run(['gh', 'run', 'watch', str(run['id']), '--repo', REPO, '--interval', '10'], timeout=1800, check=True)
        info = json.loads(gh('run', 'view', str(run['id']), '--repo', REPO, '--json', 'status,conclusion,url,jobs'))
    jobs = {job['name']:job['conclusion'] for job in info['jobs']}
    steps = {step['name']:step['conclusion'] for job in info['jobs'] for step in job['steps']}
    print(json.dumps({'run_id':run['id'], 'url':info['url'], 'status':info['status'], 'conclusion':info['conclusion'],
                      'build':jobs.get('build'), 'deploy':jobs.get('deploy'), 'pages':steps.get('Verify live GitHub Pages edition')}), flush=True)
    return info['status']=='completed' and info['conclusion']==jobs.get('build')==jobs.get('deploy')==steps.get('Verify live GitHub Pages edition')=='success'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True, help='Full SHA of the verified main input or fallback revision')
    args = parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}', args.commit):
        parser.error('--commit requires a full commit SHA')
    run = dispatch(args.commit)
    print(json.dumps({'run_id':run['id'], 'url':run['html_url']}), flush=True)
    raise SystemExit(0 if verify(run) else 1)


if __name__ == '__main__':
    main()

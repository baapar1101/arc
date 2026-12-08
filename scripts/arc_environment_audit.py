#!/usr/bin/env python3
"""Read-only, redacted ARC environment audit using an existing authenticated gh.
Run on a trusted operator computer; no new credentials or permissions requested.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

REPO = 'baapar1101/arc'
BASE = 'repos/' + REPO
ENVIRONMENT = 'arc-staging-db-operator'
ENV = BASE + '/environments/' + ENVIRONMENT
SECRET = 'ARC_MIGRATION_DATABASE_URL'
OUTPUT = 'arc-github-environment-audit.json'

class AuditError(Exception):
    pass


def gh_get(path):
    exe = shutil.which('gh')
    if not exe:
        raise AuditError('cli_unavailable')
    env = os.environ.copy()
    env.pop('GH_DEBUG', None)
    env.update(GH_PROMPT_DISABLED='1', GH_NO_UPDATE_NOTIFIER='1', GH_NO_EXTENSION_UPDATE_NOTIFIER='1')
    try:
        result = subprocess.run([exe, 'api', '--hostname', 'github.com', '--method', 'GET', '-H', 'Accept: application/vnd.github+json', path], env=env, capture_output=True, timeout=30, check=False)
        if result.returncode or len(result.stdout) > 2_000_000:
            raise AuditError('api_unavailable')
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            raise AuditError('unexpected_response')
        return data
    except (OSError, subprocess.TimeoutExpired, ValueError):
        raise AuditError('api_unavailable') from None


def inventory(get, path, key, identity):
    items = []
    total = None
    seen = set()
    for page in range(1, 21):
        data = get(f'{path}?per_page=100&page={page}')
        n = data.get('total_count')
        rows = data.get(key)
        if type(n) is not int or not 0 <= n <= 2000 or not isinstance(rows, list):
            raise AuditError('invalid_inventory')
        if total is None:
            total = n
        if n != total or len(rows) > 100:
            raise AuditError('inventory_changed')
        for row in rows:
            if not isinstance(row, dict):
                raise AuditError('invalid_inventory')
            identifier = identity(row)
            if not identifier or identifier in seen:
                raise AuditError('duplicate_or_missing_identity')
            seen.add(identifier)
            items.append(row)
        if len(items) == total:
            return items
        if not rows or len(items) > total:
            raise AuditError('incomplete_inventory')
    raise AuditError('inventory_limit')


def audit(get=gh_get):
    checks = {}
    def record(name, value):
        checks[name] = 'PASS' if value is True else 'FAIL' if value is False else 'UNVERIFIED'
    def attempt(fn):
        try:
            return fn()
        except (AuditError, KeyError, TypeError, AttributeError, ValueError):
            return None
    repo = attempt(lambda: get(BASE))
    identity = None if repo is None else str(repo.get('full_name','')).lower() == REPO
    record('repository_identity', identity)
    record('default_branch_master', None if repo is None else repo.get('default_branch') == 'master')
    permissions = repo.get('permissions') if isinstance(repo,dict) else None
    record('administrator_access', permissions.get('admin') if isinstance(permissions,dict) and type(permissions.get('admin')) is bool else None)
    env = attempt(lambda: get(ENV)) if identity is True else None
    valid_env = None if env is None else env.get('name') == ENVIRONMENT
    record('environment_identity', valid_env)
    rules = env.get('protection_rules') if valid_env is True else None
    required = [r for r in rules if isinstance(r,dict) and r.get('type') == 'required_reviewers'] if isinstance(rules,list) else None
    reviewers = required[0].get('reviewers') if required is not None and len(required)==1 else None
    record('required_reviewers_configured', None if required is None else len(required)==1 and isinstance(reviewers,list) and bool(reviewers) and all(isinstance(r,dict) and r.get('type') in ('User','Team') and isinstance(r.get('reviewer'),dict) and bool(r['reviewer'].get('id')) for r in reviewers))
    record('prevent_self_review', None if required is None else len(required)==1 and required[0].get('prevent_self_review') is True)
    bypass = env.get('can_admins_bypass') if valid_env is True else None
    record('admin_bypass_disabled', not bypass if type(bypass) is bool else None)
    policy = env.get('deployment_branch_policy') if valid_env is True else None
    record('custom_branch_policy', None if not isinstance(policy,dict) else policy.get('custom_branch_policies') is True and policy.get('protected_branches') is False)
    branches = attempt(lambda: inventory(get, ENV+'/deployment-branch-policies', 'branch_policies', lambda r: r.get('id'))) if valid_env is True else None
    if branches is None:
        branch_ok = None
    elif len(branches) != 1 or branches[0].get('name') != 'master':
        branch_ok = False
    elif branches[0].get('type') is None:
        branch_ok = None
    else:
        branch_ok = branches[0].get('type') == 'branch'
    record('master_branch_only_no_tags', branch_ok)
    def names(path):
        def key(row):
            name = row.get('name')
            return name.upper() if isinstance(name,str) and name else None
        return {key(r) for r in inventory(get,path,'secrets',key)}
    env_names = attempt(lambda: names(ENV+'/secrets')) if valid_env is True else None
    repo_names = attempt(lambda: names(BASE+'/actions/secrets')) if identity is True else None
    record('environment_secret_name_present', None if env_names is None else SECRET in env_names)
    record('repository_secret_collision_absent', None if repo_names is None else SECRET not in repo_names)
    owner_type = repo.get('owner',{}).get('type') if isinstance(repo,dict) and isinstance(repo.get('owner'),dict) else None
    if identity is True and owner_type == 'User':
        checks['organization_secret_collision_absent'] = 'NOT_APPLICABLE'
    else:
        org_names = attempt(lambda: names(BASE+'/actions/organization-secrets')) if identity is True and owner_type == 'Organization' else None
        record('organization_secret_collision_absent', None if org_names is None else SECRET not in org_names)
    overall = 'FAIL' if 'FAIL' in checks.values() else 'UNVERIFIED' if 'UNVERIFIED' in checks.values() else 'PASS'
    return {'schema':'arc-environment-audit-v1', 'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(), 'repository':REPO, 'environment':ENVIRONMENT, 'checks':checks, 'metadata_screen':overall,
            'independent_reviewer_verified':False, 'credential_target_verified':False, 'schema_reviewed':False, 'bootstrap_authorized':False, 'migration_authorized':False, 'production_ready':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', action='store_true', help='Perform fixed read-only GitHub API checks')
    args=parser.parse_args()
    if not args.audit or any(os.environ.get(k) for k in ('CI','GITHUB_ACTIONS','VERCEL','VERCEL_ENV')):
        print('Refused: use --audit on a trusted operator computer outside CI.',file=sys.stderr)
        return 1
    if not shutil.which('gh'):
        print('Refused: GitHub CLI not found.',file=sys.stderr)
        return 1
    output=Path.cwd()/OUTPUT
    if output.exists() or output.is_symlink():
        print('Refused: preserve the existing report first.',file=sys.stderr)
        return 1
    receipt=audit()
    try:
        fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(receipt,f,indent=2)
            f.write('\n')
    except OSError:
        print('Could not save receipt.',file=sys.stderr)
        return 1
    print('Metadata screen: '+receipt['metadata_screen']+'. Saved '+OUTPUT)
    return 0 if receipt['metadata_screen']=='PASS' else 2

if __name__=='__main__':
    sys.exit(main())

import copy
import json
import unittest
from unittest.mock import patch
import arc_environment_audit as a


def fixture(owner='User'):
    return {
        a.BASE: {'full_name':a.REPO,'default_branch':'master','permissions':{'admin':True},'owner':{'type':owner}},
        a.ENV: {'name':a.ENVIRONMENT,'can_admins_bypass':False,'protection_rules':[{'type':'required_reviewers','prevent_self_review':True,'reviewers':[{'type':'User','reviewer':{'id':1,'login':'PRIVATE_FIXTURE'}}]}],'deployment_branch_policy':{'custom_branch_policies':True,'protected_branches':False}},
        a.ENV+'/deployment-branch-policies': {'total_count':1,'branch_policies':[{'id':1,'name':'master','type':'branch'}]},
        a.ENV+'/secrets': {'total_count':1,'secrets':[{'name':a.SECRET}]},
        a.BASE+'/actions/secrets': {'total_count':1,'secrets':[{'name':'PRIVATE_SECRET_NAME'}]},
        a.BASE+'/actions/organization-secrets': {'total_count':0,'secrets':[]}
    }


def get_from(data):
    def get(path):
        try: return copy.deepcopy(data[path.split('?')[0]])
        except KeyError: raise a.AuditError('private fixture error') from None
    return get

class AuditTests(unittest.TestCase):
    def run_fixture(self,data): return a.audit(get_from(data))
    def test_pass_is_not_authorization(self):
        r=self.run_fixture(fixture()); self.assertEqual(r['metadata_screen'],'PASS')
        self.assertFalse(r['bootstrap_authorized']); self.assertFalse(r['migration_authorized']); self.assertFalse(r['credential_target_verified'])
        self.assertNotIn('PRIVATE_FIXTURE',json.dumps(r)); self.assertNotIn('PRIVATE_SECRET_NAME',json.dumps(r))
    def test_missing_bypass_is_unverified(self):
        d=fixture(); del d[a.ENV]['can_admins_bypass']; r=self.run_fixture(d); self.assertEqual(r['metadata_screen'],'UNVERIFIED')
    def test_bypass_enabled_fails(self):
        d=fixture(); d[a.ENV]['can_admins_bypass']=True; self.assertEqual(self.run_fixture(d)['metadata_screen'],'FAIL')
    def test_wrong_branch_type_fails(self):
        d=fixture(); d[a.ENV+'/deployment-branch-policies']['branch_policies'][0]['type']='tag'; self.assertEqual(self.run_fixture(d)['metadata_screen'],'FAIL')
    def test_missing_branch_type_unverified(self):
        d=fixture(); del d[a.ENV+'/deployment-branch-policies']['branch_policies'][0]['type']; self.assertEqual(self.run_fixture(d)['metadata_screen'],'UNVERIFIED')
    def test_no_reviewers_fails(self):
        d=fixture(); d[a.ENV]['protection_rules'][0]['reviewers']=[]; self.assertEqual(self.run_fixture(d)['metadata_screen'],'FAIL')
    def test_repo_collision_fails(self):
        d=fixture(); d[a.BASE+'/actions/secrets']['secrets']=[{'name':a.SECRET.lower()}]; self.assertEqual(self.run_fixture(d)['metadata_screen'],'FAIL')
    def test_org_collision_fails(self):
        d=fixture('Organization'); d[a.BASE+'/actions/organization-secrets']={'total_count':1,'secrets':[{'name':a.SECRET}]}; self.assertEqual(self.run_fixture(d)['metadata_screen'],'FAIL')
    def test_inaccessible_endpoint_unverified(self):
        d=fixture(); del d[a.ENV+'/secrets']; self.assertEqual(self.run_fixture(d)['metadata_screen'],'UNVERIFIED')
    def test_incomplete_inventory_unverified(self):
        d=fixture(); d[a.BASE+'/actions/secrets']['total_count']=2; self.assertEqual(self.run_fixture(d)['metadata_screen'],'UNVERIFIED')
    def test_paginated_inventory(self):
        def get(path):
            p=int(path.split('page=')[-1]); ids=range(100) if p==1 else [100]
            return {'total_count':101,'items':[{'id':i+1} for i in ids]}
        self.assertEqual(len(a.inventory(get,'x','items',lambda r:r['id'])),101)
    def test_default_refused(self):
        with patch.object(a.sys,'argv',['audit']),patch.object(a,'audit') as run:
            self.assertEqual(a.main(),1); run.assert_not_called()
    def test_ci_refused(self):
        with patch.object(a.sys,'argv',['audit','--audit']),patch.dict(a.os.environ,{'CI':'true'}),patch.object(a,'audit') as run:
            self.assertEqual(a.main(),1); run.assert_not_called()
    def test_api_only_get(self):
        with patch.object(a.shutil,'which',return_value='/trusted/gh'),patch.object(a.subprocess,'run') as run:
            run.return_value.returncode=0; run.return_value.stdout=b'{}'; a.gh_get(a.BASE)
            args=run.call_args.args[0]; self.assertIn('GET',args); self.assertIn('github.com',args); self.assertNotIn('POST',args)

if __name__=='__main__': unittest.main()

import io,json,os,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
from urs.workspace import Workspace,AccessDenied
from urs.workflow import Blocked
from urs.account_admin import designate
from urs.api_connection import check
class ProjectConnectionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=self.enterContext(tempfile.TemporaryDirectory());self.w=Workspace(Path(self.tmp)/'fixture.sqlite')
  for who in ('boss','worker'):self.w.add_user(who,'fixture-password-123')
  designate(self.w,'boss');self.w.save_ai_settings('boss',{'model':'fixture-model','effort':None,'max_output_tokens':5000});self.project=self.w.create_project('worker','Old title')
 def test_rename_persistence_owner_stale_and_validation(self):
  with self.assertRaises(AccessDenied):self.w.rename_project('boss',self.project,'new','Old title')
  for title in ('',' '*3,'x'*201,12):
   with self.assertRaises(ValueError):self.w.rename_project('worker',self.project,title,'Old title')
  self.w.rename_project('worker',self.project,' 새 프로젝트 ','Old title');self.assertEqual(Workspace(self.w.workflow.path).projects('worker')[0]['title'],'새 프로젝트')
  with self.assertRaises(Blocked):self.w.rename_project('worker',self.project,'bad','Old title')
 def test_check_missing_and_owner_guard_no_network(self):
  with patch.dict(os.environ,{},clear=True),patch('urllib.request.urlopen') as net:
   self.assertEqual(check(self.w,'boss')['status'],'MISSING_KEY')
   with self.assertRaises(AccessDenied):check(self.w,'worker')
   net.assert_not_called()
 def test_explicit_model_get_only_no_key_in_result(self):
  with patch.dict(os.environ,{'URS_OPENAI_API_KEY':'fixture-secret'},clear=True),patch('urllib.request.urlopen',return_value=io.BytesIO(b'{"id":"fixture-model"}')) as net:
   result=check(self.w,'boss');req=net.call_args.args[0];self.assertEqual(req.get_method(),'GET');self.assertEqual(req.full_url,'https://api.openai.com/v1/models/fixture-model');self.assertIsNone(req.data);self.assertEqual(result['status'],'CONNECTED');self.assertFalse(result['generation_tested']);self.assertNotIn('fixture-secret',json.dumps(result))
 def test_failure_messages_do_not_echo_provider_body(self):
  for code,state in ((401,'AUTH_REJECTED'),(403,'PERMISSION_DENIED'),(404,'MODEL_UNAVAILABLE'),(429,'RATE_LIMITED'),(500,'PROVIDER_ERROR')):
   with self.subTest(code=code),patch.dict(os.environ,{'OPENAI_API_KEY':'fixture-secret'},clear=True),patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError('https://api.openai.com',code,'fixture-secret',{},io.BytesIO(b'fixture-secret'))):
    result=check(self.w,'boss');self.assertEqual(result['status'],state);self.assertNotIn('fixture-secret',json.dumps(result))

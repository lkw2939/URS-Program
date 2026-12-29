import sys,tempfile,unittest,json,io,threading,http.client,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows_public_host as public
from urs.workspace import Workspace
from urs.web import make_app
TOKEN='fixtureAUTHTOKENvalue123456789_SecretForFixtureOnly'
class PublicTests(unittest.TestCase):
 def test_token_value_and_official_command_are_parsed_without_executing(self):
  self.assertEqual(public.protected_config(TOKEN)['authtoken'],TOKEN);self.assertEqual(public.protected_config('ngrok config add-authtoken '+TOKEN)['authtoken'],TOKEN)
  for value in ['1234','sk-'+TOKEN,'ghp_'+TOKEN,TOKEN+';whoami','ngrok config add-authtoken x']:
   with self.assertRaises(ValueError):public.protected_config(value)
 def test_only_provider_https_root_url_is_shared(self):
  self.assertEqual(public.public_url({'tunnels':[{'public_url':'http://fixture.ngrok-free.app'},{'public_url':'https://fixture.ngrok-free.app'}]}),'https://fixture.ngrok-free.app')
  for value in ['http://fixture.ngrok-free.app','https://evil.invalid','https://fixture.ngrok-free.app/?token=private','https://user:password@fixture.ngrok-free.app','https://fixture.ngrok-free.app/#secret']:
   with self.assertRaises(ValueError):public.public_url({'tunnels':[{'public_url':value}]})
 def test_agent_output_is_redacted_before_persistence(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);(root/'agent.json').write_text(json.dumps(public.protected_config(TOKEN)))
   class Child:
    pid=123;returncode=1;n=0;stdout=io.BytesIO(('invalid token: '+TOKEN+'\n').encode())
    def poll(inner):inner.n+=1;return None if inner.n==1 else 1
   with patch('windows_public_host.subprocess.Popen',return_value=Child()) as start,patch('windows_public_host.urllib.request.OpenerDirector.open',return_value=io.BytesIO(json.dumps({'tunnels':[{'public_url':'https://fixture.ngrok-free.app'}]}).encode())),patch('windows_public_host.time.sleep'):
    public.run(root)
   log=(root/'runtime/agent.log').read_text();self.assertNotIn(TOKEN,log);self.assertIn('[REDACTED]',log);self.assertNotIn(TOKEN,' '.join(start.call_args.args[0]));self.assertIn('--inspect=false',start.call_args.args[0]);self.assertNotIn(TOKEN,(root/'runtime/status.json').read_text())
 def test_config_cli_uses_stdin_and_does_not_echo_token(self):
  with tempfile.TemporaryDirectory() as folder:
   result=subprocess.run([sys.executable,str(Path(public.__file__)),'--root',folder,'--save-config'],input=TOKEN,text=True,capture_output=True,check=True)
   self.assertNotIn(TOKEN,result.stdout+result.stderr);self.assertEqual(json.loads((Path(folder)/'agent.json').read_text())['authtoken'],TOKEN)
 def test_proxy_https_secure_cookie_hsts_origin_and_user_isolation(self):
  with tempfile.TemporaryDirectory() as folder:
   w=Workspace(Path(folder)/'test.sqlite');w.add_user('fixture','fixture-password-123');w.add_user('other','fixture-password-456');project=w.create_project('other','private-other');server=make_app(w,0);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
   def request(method,path,body=None,headers=None):
    connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);encoded=json.dumps(body) if body is not None else None;connection.request(method,path,encoded,{'Content-Type':'application/json',**(headers or {})});r=connection.getresponse();data=r.read();result=(r.status,dict(r.getheaders()),data);connection.close();return result
   try:
    proxy={'Host':'fixture.ngrok-free.app','Origin':'https://fixture.ngrok-free.app','X-Forwarded-Proto':'https'}
    status,headers,body=request('POST','/api/login',{'username':'fixture','password':'fixture-password-123'},proxy);self.assertEqual(status,200);self.assertIn('; Secure',headers['Set-Cookie']);self.assertIn('HttpOnly',headers['Set-Cookie']);self.assertIn('SameSite=Strict',headers['Set-Cookie']);self.assertEqual(headers['Strict-Transport-Security'],'max-age=31536000')
    cookie=headers['Set-Cookie'].split(';')[0];csrf=json.loads(body)['csrf'];session={**proxy,'Cookie':cookie,'X-CSRF-Token':csrf}
    self.assertEqual(request('GET',f'/api/projects/{project}/documents',headers=session)[0],403)
    self.assertEqual(request('POST','/api/projects',{'title':'blocked'}, {**session,'Origin':'https://evil.invalid'})[0],403)
    self.assertEqual(request('POST','/api/projects',{'title':'blocked'}, {**session,'X-CSRF-Token':''})[0],403)
    self.assertEqual(request('POST','/api/admin/accounts',{'username':'bad'},session)[0],403)
    status,headers,_=request('GET','/api/me?x=1',headers={'Host':'fixture.ngrok-free.app','X-Forwarded-Proto':'http'});self.assertEqual(status,308);self.assertEqual(headers['Location'],'https://fixture.ngrok-free.app/api/me?x=1')
    status,headers,_=request('POST','/api/login',{'username':'fixture','password':'fixture-password-123'});self.assertEqual(status,200);self.assertNotIn('; Secure',headers['Set-Cookie'])
    with w.workflow.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM ai_usage').fetchone()[0],0)
   finally:server.shutdown();server.server_close();t.join()
if __name__=='__main__':unittest.main()

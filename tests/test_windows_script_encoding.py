"""Byte/parameter entry-point regressions; no Windows state, network or customer DB."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PWSH=Path('/tmp/urs-pwsh-parser/runtime/pwsh')
BOM=b'\xef\xbb\xbf'
ENV={**os.environ,'XDG_CACHE_HOME':'/tmp/urs-pwsh-parser/cache','XDG_CONFIG_HOME':'/tmp/urs-pwsh-parser/config','XDG_DATA_HOME':'/tmp/urs-pwsh-parser/data','POWERSHELL_TELEMETRY_OPTOUT':'1'}
class WindowsScriptEncodingTests(unittest.TestCase):
 def run_ps(self,args):
  return subprocess.run([str(PWSH),'-NoProfile',*args],cwd=ROOT,env=ENV,text=True,capture_output=True,timeout=15)
 def test_windows_entry_files_have_one_bom_and_no_invisible_command_prefix(self):
  files=sorted(ROOT.glob('WINDOWS-*.ps1'));self.assertGreaterEqual(len(files),5)
  for p in files:
   with self.subTest(script=p.name):
    data=p.read_bytes();self.assertTrue(data.startswith(BOM));self.assertFalse(data.startswith(BOM+BOM));self.assertTrue(data.decode('utf-8-sig').startswith('param('))
 def test_parameter_ast_is_present_not_just_free_of_syntax_errors(self):
  code="$t=$null;$e=$null;Get-ChildItem WINDOWS-*.ps1 | ForEach-Object {$a=[System.Management.Automation.Language.Parser]::ParseFile($_.FullName,[ref]$t,[ref]$e);if($e -or -not $a.ParamBlock){throw ('invalid parameter entry: '+$_.Name)}};Write-Output 'PASS parameter blocks'"
  p=self.run_ps(['-Command',code]);self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertIn('PASS parameter blocks',p.stdout)
 def test_actual_file_invocation_binds_source_argument_then_stops_at_safe_url_guard(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder)/'missing-app'
   p=self.run_ps(['-File',str(ROOT/'WINDOWS-SHARING-UPDATE.ps1'),'-SourceBase','https://invalid.example/not-a-release','-AppRoot',str(root)])
   self.assertEqual(p.returncode,1);self.assertIn('정확한 URS 패치 버전 주소가 필요합니다.',p.stdout);self.assertNotIn('param',p.stderr);self.assertFalse(root.exists())
 def test_valid_source_argument_reaches_installation_guard_without_network_or_writes(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder)/'missing-app';url='https://raw.githubusercontent.com/lkw2939/URS-Program/'+'0'*40
   p=self.run_ps(['-File',str(ROOT/'WINDOWS-SHARING-UPDATE.ps1'),'-SourceBase',url,'-AppRoot',str(root)])
   self.assertEqual(p.returncode,1);self.assertIn('기존 URS 설치·데이터·자동 실행 도우미를 찾지 못했습니다.',p.stdout);self.assertNotIn('정확한 URS 패치 버전',p.stdout);self.assertNotIn('param',p.stderr);self.assertFalse(root.exists())
 def test_double_bom_control_reproduces_parameter_binding_failure(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder)/'double-bom.ps1';p.write_bytes(BOM+BOM+b"param([string]$SourceBase)\nWrite-Output ('BOUND:'+ $SourceBase)\n")
   result=self.run_ps(['-File',str(p),'-SourceBase','fixture-bound-value']);self.assertIn('param',result.stderr);self.assertNotIn('BOUND:fixture-bound-value',result.stdout)
if __name__=='__main__':unittest.main()

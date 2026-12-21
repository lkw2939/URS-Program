"""Isolated stored-report fixtures: render the common baseline once per test class.

Every case receives its own SQLite backup and fresh fixture provider. Assertions,
subsequent report generation, CSS edits, browser audits and paid-call guards are
unchanged. This avoids repeatedly generating the same baseline just to test
independent operations on an already saved report; it never patches production.
"""
import copy,sqlite3,tempfile
from contextlib import closing
from pathlib import Path
from html_fixtures import ReportAI
from urs.workspace import Workspace

def backup(source,destination):
 with closing(sqlite3.connect(source)) as src,closing(sqlite3.connect(destination)) as dst:src.backup(dst)

def clone_seed(case):
 seed=type(case).__dict__.get('_stored_report_seed')
 if seed is None:return False
 case.tmp=tempfile.TemporaryDirectory();case.addCleanup(case.tmp.cleanup);path=Path(case.tmp.name)/seed['name'];backup(seed['path'],path);case.w=Workspace(path)
 for name,value in seed['attributes'].items():setattr(case,name,copy.deepcopy(value))
 provider=ReportAI(seed['raw']);provider.calls=copy.deepcopy(seed['calls']);case.w.processing.provider=provider
 if seed['has_provider']:case.provider=provider
 return True

def store_seed(case):
 folder=tempfile.TemporaryDirectory();case.addClassCleanup(folder.cleanup);path=Path(folder.name)/'baseline.sqlite';backup(case.w.workflow.path,path);provider=case.w.processing.provider
 attributes={k:copy.deepcopy(v) for k,v in vars(case).items() if not k.startswith('_') and k not in ('tmp','w','provider','network')}
 type(case)._stored_report_seed={'directory':folder,'path':path,'name':Path(case.w.workflow.path).name,'attributes':attributes,'raw':provider.raw,'calls':copy.deepcopy(provider.calls),'has_provider':hasattr(case,'provider')}

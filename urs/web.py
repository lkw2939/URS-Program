"""Loopback employee application. Public deployment requires an HTTPS proxy."""
import base64
import binascii
import hmac
import json
import re
import sqlite3
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from urs.workflow import Blocked
from urs.ai import AIBlocked, AIError
from urs.ai_settings import SettingsError
from urs.costing import CostError
from urs.workspace import AccessDenied, Unauthorized, MAX_PDF
from urs.account_admin import AccountInputError
from urs.publications import PublicationInputError
from urs.word_source import WordSourceError
from urs.read_scope import scoped

STATIC = Path(__file__).resolve().parents[1] / 'static'


def make_app(workspace, port=8795, secure_cookie=False):
    __import__('urs.layout_edit',fromlist=['recover']).recover(workspace)
    from urs.report_tasks import ReportTasks
    tasks=ReportTasks(workspace)
    from urs import targets
    target_tasks=targets.Tasks(workspace)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def https_hint(self):
            # A proxy hint may only strengthen cookies, never turn Secure off.
            return bool(secure_cookie or self.headers.get('X-Forwarded-Proto','').split(',')[0].strip().lower()=='https' or urlparse(self.headers.get('Origin','')).scheme=='https')

        def reply(self, code, body, kind='application/json; charset=utf-8', cookie=None, attachment=None, report=False, review=False, library=False):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if self.https_hint():self.send_header('Strict-Transport-Security','max-age=31536000')

            inline_ui=urlparse(self.path).path=='/' and parse_qs(urlparse(self.path).query).get('inline_css')==['1']
            self.send_header('Content-Security-Policy',
                "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'" if library else
                "sandbox allow-scripts allow-modals; default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval' blob: https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com; worker-src blob: https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com; connect-src https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com; img-src data: blob: https:; style-src 'unsafe-inline' https:; font-src data: blob: https:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'" if report else
                "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'" if review else
                "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-src 'self'; frame-ancestors "+("'self'" if inline_ui else "'none'")+"; base-uri 'none'; form-action 'self'")
            if cookie:
                self.send_header('Set-Cookie', cookie)
            if attachment:
                from urllib.parse import quote
                self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(attachment, safe=''))
            self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass  # User closed/switched a preview; not an AI failure.

        def cookie(self, token, expire=False):
            return ('urs_session=' + token + '; Path=/; HttpOnly; SameSite=Strict; Max-Age=' +
                    ('0' if expire else '28800') + ('; Secure' if self.https_hint() else ''))

        def token(self):
            cookie = SimpleCookie()
            cookie.load(self.headers.get('Cookie', ''))
            return cookie['urs_session'].value if 'urs_session' in cookie else ''

        def do_GET(self):
            self.dispatch(False)

        def do_POST(self):
            with self.server.patch_lock:
                if self.server.draining:
                    self.reply(503,{'error':'업데이트 적용 대기 중입니다. 진행 중인 작업이 끝나면 자동 재시작합니다. 잠시 후 다시 시도하세요.'});return
                self.server.writes+=1
            try:self.dispatch(True)
            finally:
                with self.server.patch_lock:self.server.writes-=1

        @scoped
        def dispatch(self, post):
            try:
                path = urlparse(self.path).path
                if self.headers.get('X-Forwarded-Proto','').split(',')[0].strip().lower()=='http':
                    host=self.headers.get('Host','')
                    if not re.fullmatch(r'[A-Za-z0-9.-]+(?::[0-9]{1,5})?',host):raise ValueError('호스트를 확인하세요.')
                    self.send_response(308);self.send_header('Location','https://'+host+self.path);self.send_header('Content-Length','0');self.send_header('Cache-Control','no-store');self.end_headers();return
                if not post and re.fullmatch(r'/documents/[a-fA-F0-9]{32}/css/?',path):
                    self.reply(200,(STATIC / 'index.html').read_bytes(),'text/html; charset=utf-8');return
                if not post and path in ('/', '/app.js', '/app.css', '/review.js', '/review.css', '/analysis.js', '/analysis-email.js', '/server-status.js', '/report-text-edit.js', '/technical-report.js', '/technical-report.css', '/shared-library.js'):
                    file = {'/': 'index.html', '/app.js': 'app.js', '/app.css': 'app.css', '/review.js':'review.js','/review.css':'review.css','/analysis.js':'analysis.js','/analysis-email.js':'analysis-email.js','/server-status.js':'server-status.js','/report-text-edit.js':'report-text-edit.js','/technical-report.js':'technical-report.js','/technical-report.css':'technical-report.css','/shared-library.js':'shared-library.js'}[path]
                    kind = {'/': 'text/html', '/app.js': 'text/javascript', '/app.css': 'text/css', '/review.js':'text/javascript','/review.css':'text/css','/analysis.js':'text/javascript','/analysis-email.js':'text/javascript','/server-status.js':'text/javascript','/report-text-edit.js':'text/javascript','/technical-report.js':'text/javascript','/technical-report.css':'text/css','/shared-library.js':'text/javascript'}[path]
                    self.reply(200, (STATIC / file).read_bytes(), kind + '; charset=utf-8')
                    return
                body = {}
                if post:
                    # Same-origin JSON plus custom CSRF header on authenticated writes.
                    if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                        raise ValueError('JSON 요청이 필요합니다.')
                    origin = self.headers.get('Origin')
                    host = self.headers.get('Host', '')
                    if origin and origin not in ('http://' + host, 'https://' + host):
                        raise AccessDenied('다른 사이트의 요청을 허용하지 않습니다.')
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= (MAX_PDF * 4 // 3 + 4096):
                        self.reply(413, {'error': '업로드 제한을 초과했습니다.'})
                        return
                    body = json.loads(self.rfile.read(size))
                    if not isinstance(body, dict):
                        raise ValueError('객체 형식이 필요합니다.')
                if post and path == '/api/login':
                    token, csrf = workspace.login(body.get('username'), body.get('password'))
                    self.reply(200, {'csrf': csrf}, cookie=self.cookie(token))
                    return
                token = self.token()
                owner, csrf = workspace.session(token)
                if post and not hmac.compare_digest(self.headers.get('X-CSRF-Token', ''), csrf):
                    raise AccessDenied('요청 인증에 실패했습니다.')
                from urs.account_admin import allowed,can_confirm
                if path in ('/api/settings/ai','/api/settings/cost','/api/settings/connection','/api/settings/report','/api/settings/report-timeout') and not allowed(workspace,owner):
                    raise AccessDenied('AI 설정은 관리자만 조회·변경할 수 있습니다.')
                if post and path=='/api/admin/account-delete':
                    from urs.account_admin import delete_account
                    self.reply(200,delete_account(workspace,owner,body));return
                if path == '/api/admin/account-access':
                    from urs.account_admin import account_access,set_access
                    self.reply(200,set_access(workspace,owner,body) if post else account_access(workspace,owner));return
                if path=='/api/library' or path.startswith('/api/library/'):
                    from urs import publications as pub
                    parts=path.strip('/').split('/');query=parse_qs(urlparse(self.path).query)
                    if path=='/api/library' and not post:self.reply(200,pub.listing(workspace,owner));return
                    if path=='/api/library/candidates' and not post:self.reply(200,pub.candidates(workspace,owner));return
                    if path in ('/api/library/candidate','/api/library/candidate-file') and not post:
                        found=pub.report_candidate(workspace,owner,query.get('document',[''])[0])
                        if path.endswith('candidate'):self.reply(200,{k:v for k,v in found.items() if k!='files'});return
                        kind=query.get('kind',[''])[0]
                        if kind!='report':raise pub.PublicationInputError('번역 URS 문서를 선택하세요.')
                        saved=found['files'][kind]
                        self.reply(200,saved['payload'],saved['mime'],attachment=saved['name'] if query.get('download')==['1'] else None,library=saved['mime'].startswith('text/html'));return
                    if path=='/api/library/submissions' and post:self.reply(201,pub.submit(workspace,owner,body));return
                    if len(parts)==4 and parts[:3]==['api','library','submissions'] and not post:self.reply(200,pub.get(workspace,owner,parts[3]));return
                    if len(parts)==5 and parts[:3]==['api','library','submissions']:
                        if parts[4]=='technical-report.html' and not post:
                            from urs.shared_technical import render
                            self.reply(200,render(workspace,owner,parts[3]),'text/html; charset=utf-8',review=True);return
                        if parts[4]=='technical-link' and post:
                            from urs.shared_technical import link
                            self.reply(200,link(workspace,owner,parts[3],body));return
                        if parts[4] in ('email-english-quote','email-english') and post:
                            from urs.email_translation import execute
                            self.reply(200,execute(workspace,owner,None,body,count=parts[4]=='email-english-quote',publication=parts[3]));return
                        if parts[4]=='remove' and post:self.reply(200,pub.remove(workspace,owner,parts[3],body));return
                        if parts[4]=='decision' and post:self.reply(200,pub.decide(workspace,owner,parts[3],body));return
                        if parts[4]=='seen' and post:
                            if body:raise PublicationInputError('새 문서 확인 요청을 확인하세요.')
                            self.reply(200,pub.mark_seen(workspace,owner,parts[3]));return
                        if parts[4] in ('report','analysis') and not post:
                            saved=pub.file(workspace,owner,parts[3],parts[4]);self.reply(200,saved['payload'],saved['mime'],attachment=saved['name'] if query.get('download')==['1'] else None,library=saved['mime'].startswith('text/html'));return
                    self.reply(404,{'error':'공유 문서 경로를 확인하세요.'});return
                if not post and path == '/api/server-status':
                    self.reply(200,self.server.patch_status());return
                if not post and path == '/api/me':
                    from urs.word_source import capabilities
                    from urs.account_admin import allowed
                    from urs.account_admin import display_name
                    self.reply(200, {'username': display_name(workspace,owner), 'csrf': csrf, 'uploads': capabilities(),'can_create_accounts':allowed(workspace,owner),'can_manage_settings':allowed(workspace,owner),'can_confirm_submissions':can_confirm(workspace,owner)})
                elif path == '/api/admin/accounts':
                    from urs.account_admin import create,allowed
                    if not allowed(workspace,owner):raise AccessDenied('직원 계정은 지정된 관리자만 만들 수 있습니다.')
                    if post:self.reply(201,create(workspace,owner,body))
                    else:self.reply(405,{'error':'계정 생성만 지원합니다. 회원 목록은 제공하지 않습니다.'})
                elif post and path == '/api/logout':
                    workspace.logout(token)
                    self.reply(200, {'ok': True}, cookie=self.cookie('', True))
                elif path == '/api/settings/connection':
                    if not post:self.reply(405,{'error':'연결 확인 버튼으로 실행하세요.'});return
                    if body:raise ValueError('연결 확인 요청을 확인하세요.')
                    from urs.api_connection import check
                    self.reply(200,check(workspace,owner))
                elif path == '/api/settings/cost':
                    from urs.cost_settings import status,save
                    self.reply(200,save(workspace,owner,body) if post else status(workspace,owner))
                elif path == '/api/settings/ai':
                    self.reply(200,workspace.save_ai_settings(owner,body) if post else workspace.ai_settings(owner))
                elif path == '/api/settings/report-timeout':
                    self.reply(200,workspace.report_timeout(owner,body['timeout_seconds']) if post else workspace.report_timeout(owner))
                elif path == '/api/settings/report':
                    self.reply(200,workspace.save_report_settings(owner,body['prompt']) if post else workspace.report_settings(owner))
                elif path == '/api/projects':
                    if post:
                        self.reply(201, {'id': workspace.create_project(owner, body['title'])})
                    else:
                        self.reply(200, workspace.projects(owner))
                else:
                    parts = path.strip('/').split('/')
                    if len(parts)==4 and parts[:2]==['api','projects'] and parts[3]=='rename' and post:
                        if set(body)!={'title','expected_title'}:raise ValueError('프로젝트 이름 변경 자료를 확인하세요.')
                        self.reply(200,workspace.rename_project(owner,parts[2],body['title'],body['expected_title']))
                    elif len(parts) == 4 and parts[:2] == ['api', 'projects'] and parts[3] == 'documents':
                        if post:
                            if set(body) != {'name', 'content'} or not isinstance(body['content'], str):
                                raise ValueError('원본 파일 이름과 데이터가 필요합니다.')
                            payload = base64.b64decode(body['content'], validate=True)
                            self.reply(201, {'id': workspace.upload(owner, parts[2], body['name'], payload)})
                        else:
                            self.reply(200, workspace.documents(owner, parts[2]))
                    elif len(parts) == 4 and parts[:2] == ['api', 'documents']:
                        document, action = parts[2:]
                        if not post and action == 'original':
                            original = workspace.original(owner, document)

                            inline=parse_qs(urlparse(self.path).query).get('view')==['1']
                            self.reply(200, original['original'], 'application/pdf', attachment=None if inline else document + '.pdf')
                        elif not post and action == 'uploaded-source':
                            source = workspace.uploaded_source(owner, document)
                            self.reply(200, source['payload'], source['mime'], attachment=source['name'])
                        elif not post and action == 'status':
                            self.reply(200, workspace.status(owner, document))
                        elif not post and action in ('verification.json','verification.html'):
                            bundle=workspace.verification_record(owner,document)
                            if action.endswith('.html'):
                                from urs.audit import html_report
                                payload=html_report(bundle);mime='text/html; charset=utf-8'
                            else:
                                payload=json.dumps(bundle,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
                            self.reply(200,payload,mime,attachment=action)
                        elif not post and action == 'detail':
                            from urs.reviews import overview
                            data = {'targets':targets.listing(workspace,owner,document),'reviews':overview(workspace,owner,document),'report_task':tasks.status(document),'status': workspace.status(owner, document), 'reports': workspace.report_availability(owner,document)}
                            for kind in ('report-metadata','image-bindings','verification','analysis'):
                                try:
                                    data[kind] = workspace.artifact(owner, document, kind)
                                except Blocked:
                                    pass
                            from urs.review_archive import listing as saved_reviews
                            data['saved_reviews']=saved_reviews(workspace,owner,document)
                            selected=data['reports']['selected']
                            data['current_report']=selected
                            data['current_review']=target_tasks.status(owner,document,f"displayed:{document}:{selected['revision']}") if selected else None
                            from urs.report_view import context
                            data['staff_report']=context(workspace,owner,document,selected,data['current_review'])
                            try:data['latest_layout']=workspace.processing.get(document,'layout-audit',data['status']['revision'])
                            except Blocked:data['latest_layout']=None
                            data['generation_contract']=__import__('urs.report_contract',fromlist=['TEXT']).TEXT
                            data['report_diagnostics']=__import__('urs.report_transport',fromlist=['diagnostics']).diagnostics(workspace.workflow,document)
                            data['layout_edit']=__import__('urs.layout_edit',fromlist=['latest']).latest(workspace,owner,document)
                            data['layout_refinement_version']=__import__('urs.layout_refinement',fromlist=['VERSION']).VERSION
                            data['image_presentation_version']=__import__('urs.image_presentation',fromlist=['VERSION']).VERSION
                            from urs.review_state import layout as current_layout
                            try:data['current_layout']=current_layout(workspace,owner,document,selected['revision'])['audit'] if selected else None
                            except Blocked:data['current_layout']={'status':'UNVERIFIED','reason':'기존 보고서는 A4 화면 검사를 받지 않았습니다. 사진 표시·배치를 점검해야 합니다.'}
                            for stage in ('verify','analyze'):
                                if tasks.status(document,stage)['state']=='running':data['reviews'][stage].update(running=True,can_run=False,blocked_reason='실행 중입니다. 결과가 저장될 때까지 기다려 주세요.')
                            from urs.flow import state as flow_state
                            data['flow']=flow_state(workspace,owner,document)
                            self.reply(200, data)
                        elif not post and action=='text-edit-context':
                            from urs.report_edits import context
                            self.reply(200,context(workspace,owner,document))
                        elif post and action=='text-edit-find':
                            from urs.report_edits import find
                            self.reply(200,find(workspace,owner,document,body))
                        elif post and action=='text-edit-save':
                            from urs.report_edits import save
                            self.reply(200,save(workspace,owner,document,body))
                        elif post and action=='workflow-step':
                            from urs.flow import enter
                            self.reply(200,enter(workspace,owner,document,body['step'],body.get('revision'),record_advance=True))
                        elif not post and action=='saved-reviews.html':
                            from urs.review_archive import history_html
                            self.reply(200,history_html(workspace,owner,document),'text/html; charset=utf-8',review=True)
                        elif not post and action in ('saved-review.html','saved-review.json','saved-review-open.html'):
                            from urs.review_archive import saved,result_html,open_html

                            key=parse_qs(urlparse(self.path).query)['key'][0]
                            if action=='saved-review.json':
                                record,_=saved(workspace,owner,document,key)
                                self.reply(200,record,'application/json; charset=utf-8',attachment='saved-review.json')
                            else:self.reply(200,(open_html if action=='saved-review-open.html' else result_html)(workspace,owner,document,key),'text/html; charset=utf-8',review=True)
                        elif not post and action=='review-result-data':

                            from urs.review_results import load
                            q=parse_qs(urlparse(self.path).query)
                            self.reply(200,load(workspace,owner,document,q['target'][0],int(q['attempt'][0])))
                        elif post and action=='correction-preview':
                            from urs.corrections import preview
                            from urs.review_results import CorrectionInputError
                            try:result=preview(workspace,owner,document,body['target'],int(body['attempt']),body['changes'])
                            except CorrectionInputError as exc:
                                self.reply(400,{'error':str(exc)});return
                            self.reply(200,result)
                        elif post and action=='correction-save':
                            from urs.corrections import save
                            from urs.review_results import CorrectionInputError
                            try:result=save(workspace,owner,document,body)
                            except CorrectionInputError as exc:
                                self.reply(400,{'error':str(exc)});return
                            self.reply(200,result)
                        elif post and action=='review-item-keep':
                            from urs.corrections import decide
                            self.reply(200,decide(workspace,owner,document,body,direct_choice=True))
                        elif post and action=='review-item-decision':
                            from urs.corrections import decide
                            self.reply(200,decide(workspace,owner,document,body))
                        elif post and action=='correction-apply':
                            from urs.corrections import apply
                            self.reply(200,apply(workspace,owner,document,body['plan_id']))
                        elif post and action=='review-prepare':
                            from urs.costing import review_quote
                            selected=workspace.report_availability(owner,document)['selected']
                            if not selected or body['stage'] not in ('verify','analyze'):raise Blocked('검증할 현재 보고서가 없습니다.')
                            target=f"displayed:{document}:{selected['revision']}"
                            info=targets.overview(workspace,owner,document,target)
                            if body.get('expected_revision')!=selected['revision'] or body.get('expected_sha256')!=info['sha256']:raise Blocked('현재 보고서가 바뀌었습니다. 화면을 새로고침해 주세요.')
                            stage=body['stage']
                            from urs.flow import enter
                            enter(workspace,owner,document,3 if stage=='analyze' else 2,selected['revision'])
                            if info['reviews'][stage]['running']:raise Blocked('이미 실행 중입니다. 결과를 기다려 주세요.')
                            self.reply(200,review_quote(workspace,owner,document,target,stage,True))
                        elif post and action=='cost-preview':
                            from urs.costing import review_quote,report_quote
                            stage=body['stage']
                            if stage=='report':result=report_quote(workspace,owner,document,True)
                            elif stage in ('verify','analyze'):
                                selected=workspace.report_availability(owner,document)['selected']
                                if not selected:raise Blocked('열람할 저장 보고서가 없습니다.')
                                result=review_quote(workspace,owner,document,f"displayed:{document}:{selected['revision']}",stage,True)
                            else:raise ValueError('실행 단계를 확인하세요.')
                            self.reply(200,result)
                        elif post and action=='current-review-run':
                            selected=workspace.report_availability(owner,document)['selected']
                            if not selected:raise Blocked('정상 저장된 보고서가 없습니다. 생성 실패 또는 배치 확인 이력을 확인하세요.')
                            if body['stage'] not in ('verify','analyze'):raise ValueError('검토 단계를 확인하세요.')
                            from urs.flow import enter
                            enter(workspace,owner,document,3 if body['stage']=='analyze' else 2,selected['revision'])
                            ident=f"displayed:{document}:{selected['revision']}"
                            visible,_=targets.get(workspace,owner,document,ident)
                            if body.get('expected_revision')!=selected['revision'] or body.get('expected_sha256')!=visible['sha256']:raise Blocked('보고서가 갱신됐거나 화면과 다릅니다. 새로고침해 현재 보고서를 확인한 뒤 실행하세요. API를 호출하지 않았습니다.')
                            from urs.costing import review_quote
                            q=review_quote(workspace,owner,document,ident,body['stage'])
                            if q['status']!='READY':raise Blocked('먼저 무료 비용 계산으로 이번 1회 예상액을 확인하세요.')
                            workspace.processing.authorized_quotes[(document,'independent_verify' if body['stage']=='verify' else 'technical_analysis')]=q['fingerprint']
                            result=target_tasks.start(owner,document,ident,body['stage'])
                            self.reply(202,{**result,'target':ident})
                        elif post and action=='target-cost-preview':
                            from urs.costing import review_quote
                            if body['stage'] not in ('verify','analyze'):raise ValueError('실행 단계를 확인하세요.')
                            self.reply(200,review_quote(workspace,owner,document,body['target'],body['stage'],True))
                        elif not post and action=='usage-preview':
                            from urs.usage_audit import server_preview
                            self.reply(200,server_preview(workspace,owner,document))
                        elif action=='review-targets':
                            if post:
                                payload=base64.b64decode(body['content'],validate=True)
                                ident=targets.register(workspace,owner,document,body['parent_revision'],body['name'],payload)
                                self.reply(201,{'id':ident})
                            else:self.reply(200,targets.listing(workspace,owner,document))
                        elif not post and action=='target-status':

                            target=parse_qs(urlparse(self.path).query)['target'][0]
                            self.reply(200,target_tasks.status(owner,document,target))
                        elif post and action=='target-run':
                            from urs.costing import review_quote
                            q=review_quote(workspace,owner,document,body['target'],body['stage'])
                            if q['status']!='READY':raise Blocked('먼저 선택 대상의 무료 비용 계산을 확인하세요.')
                            workspace.processing.authorized_quotes[(document,'independent_verify' if body['stage']=='verify' else 'technical_analysis')]=q['fingerprint']
                            if body['stage'] not in ('verify','analyze'):raise ValueError('검토 단계를 확인하세요.')
                            self.reply(202,target_tasks.start(owner,document,body['target'],body['stage']))
                        elif not post and action in ('target.html','target-result.html'):

                            q=parse_qs(urlparse(self.path).query);ident=q['target'][0]
                            if action=='target.html':
                                row,_=targets.get(workspace,owner,document,ident)
                                self.reply(200,bytes(row['payload']),'text/html; charset=utf-8',attachment=('stored-r'+str(row['parent_revision'])+'.raw.html' if row['kind']=='stored_revision' else 'registered-a4.html'),report=True)
                            else:
                                stage=q['stage'][0]
                                if stage not in ('verify','analyze'):raise ValueError('검토 단계를 확인하세요.')
                                self.reply(200,targets.result_html(workspace,owner,document,ident,stage,int(q['attempt'][0])),'text/html; charset=utf-8',review=True)
                        elif not post and action in ('review-verification.html','review-analysis.html'):
                            from urs.reviews import result_html

                            query=parse_qs(urlparse(self.path).query)
                            attempt=int(query['attempt'][0]) if 'attempt' in query else None
                            revision=int(query['revision'][0]) if 'revision' in query else None
                            self.reply(200,result_html(workspace,owner,document,'verify' if action=='review-verification.html' else 'analyze',attempt,revision),'text/html; charset=utf-8',review=True)
                        elif not post and action in ('verify-task','analyze-task'):
                            workspace.original(owner,document)
                            self.reply(200,tasks.status(document,'verify' if action=='verify-task' else 'analyze'))
                        elif not post and action == 'stored-review.zip':

                            query=parse_qs(urlparse(self.path).query)
                            revision=int(query.get('revision',[workspace.status(owner,document)['revision']])[0])
                            self.reply(200,workspace.stored_report_review(owner,document,revision),'application/zip',attachment=f'stored-html-r{revision}.zip')
                        elif not post and action in ('report.html','report.raw.html'):

                            query=parse_qs(urlparse(self.path).query)
                            revision=int(query['revision'][0]) if 'revision' in query else None
                            self.reply(200,workspace.report_html(owner,document,action=='report.raw.html',revision),
                                'text/html; charset=utf-8',attachment='report.raw.html' if action=='report.raw.html' else None,report=True)
                        elif not post and (action.startswith('draft-') or action.startswith('final-')):
                            final = action.startswith('final-')
                            kind = action.split('-',1)[1]
                            payload = workspace.export(owner,document,kind,final)
                            mime = 'application/pdf' if kind.endswith('.pdf') else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
                            self.reply(200,payload,mime,attachment=action)
                        elif post and action == 'approve':
                            from urs.flow import enter
                            enter(workspace,owner,document,4,body['revision'])
                            self.reply(200,workspace.approve_document(owner,document,body['revision'],body['note'],body['reviewed_outputs']))
                        elif post and action=='layout-check':
                            from urs.flow import enter
                            from urs.review_state import check_layout
                            enter(workspace,owner,document,1,body['revision'])
                            self.reply(200,check_layout(workspace,owner,document,body['revision'],body['expected_sha256']))
                        elif not post and action in ('technical-report','technical-report.html'):
                            from urs.unified_technical import load,fragment,document as technical_document
                            info=load(workspace,owner,document)
                            self.reply(200,{'html':fragment(info),'source':info['fingerprint'],'revision':info['revision'],'completed':info['completed']} if action=='technical-report' else technical_document(info),'application/json; charset=utf-8' if action=='technical-report' else 'text/html; charset=utf-8',review=action=='technical-report.html')
                        elif post and action in ('email-english-quote','email-english'):
                            from urs.email_translation import execute
                            self.reply(200,execute(workspace,owner,document,body,count=action=='email-english-quote'))
                        elif post and action=='technical-question-note':
                            from urs.unified_technical import save_note
                            self.reply(200,save_note(workspace,owner,document,body))
                        elif not post and action in ('customer-questions.html','customer-report.html'):

                            query=parse_qs(urlparse(self.path).query)
                            from urs.customer_questions import collect,render
                            from urs.question_marks import build
                            info=collect(workspace,owner,document)
                            if query.get('revision',[''])[0] and query['revision'][0]!=str(info['revision']) or query.get('source',[''])[0] and query['source'][0]!=info['question_fingerprint']:raise Blocked('보고서 또는 최신 고객 질문이 변경됐습니다. 고객 질문 문서를 새로고침하세요.')
                            marked,manifest=build(info)
                            self.reply(200,marked if action=='customer-report.html' else render(info,manifest['locations'],workspace),'text/html; charset=utf-8',attachment=action if query.get('download',[''])[0]=='1' else None,report=action=='customer-report.html',review=action=='customer-questions.html')
                        elif not post and action == 'review-css-targets':
                            from urs.scoped_css import context
                            self.reply(200,context(workspace,owner,document))
                        elif post and action == 'review-css-edit':
                            from urs.flow import enter
                            from urs import layout_edit
                            enter(workspace,owner,document,2,body['revision'])
                            self.reply(202,layout_edit.start(workspace,owner,document,body['revision'],body.get('notes',''),body['scope'],body.get('references')))
                        elif action == 'layout-edit':
                            from urs import layout_edit
                            if post:
                                from urs.flow import enter
                                enter(workspace,owner,document,1,body['revision'])
                                self.reply(202,layout_edit.start(workspace,owner,document,body['revision'],body.get('notes','')))
                            else:self.reply(200,layout_edit.latest(workspace,owner,document))
                        elif not post and action == 'report-task':
                            workspace.original(owner,document)
                            self.reply(200,tasks.status(document))
                        elif post and action == 'run':
                            if set(body)=={'stage','background'} and body['background'] is True and body['stage'] in ('verify','analyze'):
                                self.reply(202,tasks.start(owner,document,body['stage']));return
                            if body=={'stage':'report','background':True}:
                                from urs.costing import report_quote
                                q=report_quote(workspace,owner,document)
                                if q['status']!='READY':raise Blocked('먼저 보고서 무료 비용 계산으로 이번 실행 예상액을 확인하세요.')
                                if q['blocked']:raise Blocked('이번 보고서 1회 예상 비용이 실행 한도를 넘습니다.')
                                workspace.processing.authorized_quotes[(document,'report_html')]=q['fingerprint']
                                self.reply(202,tasks.start(owner,document));return
                            if set(body) != {'stage'}:
                                raise ValueError('검증 상태는 서버만 기록할 수 있습니다.')
                            if body['stage'] not in ('source','report','verify','analyze'):
                                self.reply(404,{'error':'존재하지 않는 단계입니다.'})
                                return
                            if body['stage'] in ('verify','analyze'):
                                from urs.reviews import run
                                self.reply(200,run(workspace,owner,document,body['stage']))
                            else:self.reply(200, workspace.run(owner, document, body['stage']))
                        else:
                            self.reply(404, {'error': '존재하지 않는 기능입니다.'})
                    else:
                        self.reply(404, {'error': '존재하지 않는 경로입니다.'})
            except Unauthorized as exc:
                self.reply(401, {'error': str(exc)})
            except AccessDenied as exc:
                self.reply(403, {'error': str(exc)})
            except Blocked as exc:
                self.reply(409, {'error': str(exc)})
            except AIBlocked as exc:
                self.reply(409, {'error': str(exc)})
            except AIError as exc:
                self.reply(502, {'error': str(exc)})
            except (SettingsError,CostError) as exc:
                self.reply(400,{'error':str(exc)})
            except AccountInputError as exc:
                self.reply(400,{'error':str(exc)})
            except WordSourceError as exc:
                self.reply(400, {'error': str(exc)})
            except PublicationInputError as exc:
                self.reply(400,{'error':str(exc)})
            except (ValueError, KeyError, TypeError, binascii.Error):
                self.reply(400, {'error': '요청을 확인해 주세요. PDF·Word 형식·크기 또는 입력이 올바르지 않습니다.'})
            except sqlite3.Error:
                self.reply(503, {'error': '저장소 작업에 실패했습니다. 잠시 후 다시 시도해 주세요.'})

    from urs.patch_server import PatchServer
    return PatchServer(('127.0.0.1', port),Handler,workspace,tasks,target_tasks)

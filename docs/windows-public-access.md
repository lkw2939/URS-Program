# Windows PC 외부 HTTPS 연결

현재 목적: PC 내부의 127.0.0.1:8795 URS를 ngrok 무료 계정의 고정 할당 주소로 연결합니다. Codespaces와 별개입니다. PC가 켜져 있고 인터넷에 연결돼 있어야 합니다. 무료 플랜 월 요청 20,000회·전송량 1GB는 무제한 운영이 아닙니다. 주소는 서비스가 할당하며 첫 방문에 Visit Site 안내가 표시될 수 있습니다.

## 설치

배포한 커밋의 WINDOWS-PUBLIC.ps1을 Windows PowerShell에서 실행합니다. SourceBase는 해당 커밋의 raw.githubusercontent.com/lkw2939/URS-Program/40자리SHA 주소입니다. UAC 승인 후 가려진 입력창에 ngrok Your Authtoken을 입력합니다. 토큰·명령은 채팅에 보내지 않습니다. Windows PIN/OpenAI API 키가 아닙니다.

기존 URS-Web-8795 소유 작업, 원본 코드 SHA와 공식 ngrok Windows 실행 파일의 Authenticode 서명을 검사합니다. 기존 진행 중 작업이 끝나기를 기다려 정상 종료한 뒤 web.py의 HTTPS 쿠키 처리와 상태 조회 JS만 보완하고 기존 서버를 다시 시작합니다. 알 수 없는 로컬 코드 변경은 자동 덮어쓰지 않습니다. 기존 보고서/DB/계정/프롬프트를 복원하거나 재생성하지 않습니다. 코드의 첫 사본만 ProgramData/URS-External/code-before-public에 보존합니다.

외부 연결은 별도 URS-External-8795 예약 작업으로 LocalService 제한 계정에서 시작합니다. Windows 암호/PIN 저장이나 공유기 인바운드 포트 개방은 필요 없습니다. 토큰은 비공개 ACL을 가진 ProgramData/URS-External/agent.json에 저장됩니다. URS 내용의 agent inspection을 끄고 상태/로그에 토큰을 가립니다. HTTPS 접속은 Secure/HttpOnly/SameSite=Strict 쿠키와 HSTS를 사용하며 기존 로그인/CSRF/프로젝트 권한을 유지합니다.

완료 대화상자에 나온 HTTPS 주소를 휴대폰 Wi-Fi를 끈 데이터 연결로 열어 URS 로그인을 확인합니다. 그다음 PC를 재부팅하고 Windows 로그인 전에도 접속되는지 별도 확인해야 실제 로그인 전 자동 시작을 확인한 것입니다. 설치 완료 대화상자만으로 이 두 확인을 대신하지 않습니다.

## 상태·종료

아래 명령의 Action은 Status, Stop, Start, Token 중 선택할 수 있습니다. Stop은 외부 연결만 비활성화하며 PC 내부 URS 보고서 작업은 중단하지 않습니다. Token은 가려진 입력창에서 토큰을 바꿉니다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$env:ProgramData\URS-External\WINDOWS-PUBLIC.ps1" -Action Status
```

실패 기록: ProgramData/URS-External/runtime/status.json 및 agent.log. 다른 프로세스가 확인용 4049 포트를 점유하면 자동 종료하지 않습니다. 토큰 오류/초기 주소 발급 실패는 무한 재시도하지 않습니다. 이미 연결된 뒤 종료되는 경우 예약 작업이 최대 3회 재시작합니다. 외부 주소 발급 대기는 60초이며 기존 URS API/보고서 대기 설정과 별개입니다.

## 시험 범위

두 통합 검사에서 임시 계정/DB로 프록시 HTTPS 로그인, Secure 쿠키, HSTS, CSRF/Origin/다른 직원 자료 차단, 로컬 HTTP 유지, 토큰 stdin 저장/로그 가림을 시험합니다. ngrok 공식 Linux CLI의 config check는 합성 토큰 구성 구문만 검사하며 인증·공개 연결을 하지 않습니다. PowerShell7 구문 검사는 Windows5.1/Task Scheduler/ACL/전자서명/Session0 동작 검증을 대신하지 않습니다.

웹 상태 조회는 로그인한 보이는 화면에서 유휴 5분마다, 패치 대기 중 5초, 오류 복구 중 30초입니다. 익명/숨긴 화면/세션 만료 뒤에는 중단합니다. 서버 업데이트 알림은 입력 중인 폼을 자동 새로고침하지 않습니다. 초기 준비 과정의 가상시계 브라우저 검사 두 건은 실패했으며 별도 external-polling-pass1/2 기록으로 보존했습니다. 이후 공개 연결 전체 검사는 실제 브라우저와 별도의 결정적 JS 타이머 검사로 분리했습니다.

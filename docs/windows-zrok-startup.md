# zrok 고정 주소 연결이 사라졌을 때와 자동 시작

## 이번에 확인된 것

사용자의 ‘서버 또 꺼짐’ 보고 직후 외부 주소를 직접 GET해 HTTP404와 zrok ‘share not found’를 확인했습니다. 이는 고정 주소를 제공하는 공유 연결이 없다는 증거이며 PC 내부 URS가 종료됐다는 증거는 아닙니다. PC localhost8795와 운영 세션은 이 환경에서 직접 접근하지 않았습니다. 기존 구성은 PowerShell의 foreground share였으며 창/로그오프/재부팅에 의존했습니다.

## 도구의 범위

WINDOWS-ZROK.ps1은 Install/Start/Stop/Status를 제공합니다. 추가 프로그램 다운로드나 새 토큰 입력 없이 앞서 설치하고 인증한 zrok2 2.0.12와 예약 이름 woodo-urs-lkw2939를 사용합니다. 기존 Windows URS-Web-8795 소유 작업이 있어야 진행합니다. 기존 문서/DB/계정/프롬프트/보고서 파일을 수정하거나 유료 API를 호출하지 않습니다.

설정 도우미만 UAC 관리자 승인으로 실행되고 실제 zrok 시작 작업은 LocalService(S-1-5-19)/ServiceAccount/Limited로 실행됩니다. Windows 비밀번호/PIN을 저장하지 않습니다. 기존 공식 Windows 압축 파일의 알려진 SHA256을 확인해 zrok2.exe만 ProgramData/URS-Zrok에 준비합니다. 백신 보호 해제/예외/격리 복원/추가 방화벽 공개는 하지 않습니다. 수동 zrok이 실행 중이면 해당 검은 공유 창에서 Ctrl+C를 누르도록 안내하며 임의 PID를 강제 종료하지 않습니다. URS 본체는 종료하지 않습니다.

인증 파일은 기존 사용자 .zrok2에서 LocalService 프로필의 별도 .zrok2로 사본을 준비합니다. 원본은 그대로 두며 재인증하지 않습니다. Go가 실제로 사용하는 Windows 서비스 사용자 프로필을 레지스트리 S-1-5-19에서 확인하며 USERPROFILE/HOME을 임의로 바꾸지 않습니다. 사본 폴더를 만들 때 원래 소유자/관리자/System/LocalService만 접근하는 ACL을 먼저 설정하고 인증 파일을 복사합니다. 다른 사용자의 기존 프로필/작업/설정은 거부합니다. 인증 파일 본문이나 토큰을 출력/공개 로그에 쓰지 않습니다.

예약 작업은 URS-Zrok-8795입니다. foreground share를 반복 띄우는 대신 zrok2의 공식 native agent를 실행합니다. agent-registry.json은 v2.0.12의 registry v3 형식으로 예약 이름과 localhost8795의 proxy 요청 한 개만 초기화합니다. 기존의 서비스 registry/identity는 반복 설치에서 덮어쓰지 않습니다. native agent가 예약 공유를 복원/재시도하고, agent 프로세스 자체가 비정상 종료되면 Windows 예약 작업이 1분 간격으로 최대999회 다시 시작합니다. 유료 AI 작업 재시도와 무관합니다. AtStartup 30초 지연, 실행시간 제한0, 중복 인스턴스 금지, 배터리 상태 때문에 임의 중단하지 않도록 등록·재조회합니다. 내부 관리용 agent console은 127.0.0.1:8899에만 묶으며 외부로 연결하는 서비스는 URS8795 하나입니다.

## 사용과 확인

고정 버전 WINDOWS-ZROK.ps1을 PC에서 실행합니다. 기본 Action은 Install입니다. 기존 수동 공유 창이 있으면 도우미 안내에 따라 그 창에서 Ctrl+C를 누르고 도우미 확인을 누릅니다. URS 서버 콘솔과 혼동하지 않습니다. 현재 수동 외부 연결을 시작 작업으로 옮기면서 잠시 연결이 중단될 수 있습니다. backend 보고서 작업은 유지됩니다.

도우미는 내부 URS HTTP200/로그인 마크업, 시작 작업 Running, 외부 고정 주소 HTTP200/동일 URS 로그인 마크업을 따로 확인합니다. 외부404, gateway502, 제공자 안내 HTTP200을 URS 정상으로 처리하지 않습니다. 실제 연결을 확인하지 못하면 미완료로 표시합니다. 60초 연결 확인 대기는 설치 도우미의 상태 확인에만 해당하며 OpenAI 응답 대기/보고서 제작을 제한하거나 중단하지 않습니다.

상태/종료/재시작 명령의 Action만 바꿀 수 있습니다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$env:ProgramData\URS-Zrok\WINDOWS-ZROK.ps1" -Action Status
```

Stop은 외부 시작 작업만 중단/비활성화합니다. URS 본체/고정 주소 예약/보고서 이력은 유지합니다. Start는 소유 확인된 기존 URS 작업이 준비되지 않은 경우에만 켜고, 외부 작업을 시작합니다. 이미 동작하는 본체를 강제로 재시작하지 않습니다. PC 전원/인터넷/절전 상태와 무료 서비스 가용성은 별도 조건입니다. 자동 시작 등록만으로 24시간 가용성을 보장하지 않습니다.

최종 운영 확인은 설치 후 모바일 데이터 접속, 이어서 PC 재부팅 후 Windows 로그인 전 같은 주소 접속입니다. 이 둘을 확인하기 전에는 ‘재부팅 후 자동 연결 완료’로 보고하지 않습니다.

## 근거와 시험 제한

구성은 openziti/zrok v2.0.12의 cmd/zrok2/agentStart.go, environment/env_v0_4/dirs.go, agent/share.go, agent/registry.go, agent/persistence.go, agent/config.go를 확인해 작성했습니다. 내부 구성의 키와 자동 복원 동작은 해당 버전에 한정합니다. native agent 실행 파일은 사용자가 앞서 해시를 검증한 Windows 배포본을 재사용합니다.

두 집중 시험에서 Microsoft PowerShell7로 전체 구문을 확인하고 실제 Write-Json/Check-Owner/Install-Profile/Read-Task/Local-Task/Health/State-Text 함수를 추출해 임시 인증 자료 사본·ACL 호출 순서 스텁·registry v3/UTF8 no-BOM·원본/기존 identity/registry 보존·외부 프로필/작업 거부·내부/외부 상태 구분을 시험합니다. 실제 ACL/Task Scheduler/Windows5.1/Session0/Go agent/재부팅은 이 Linux 환경에서 시험하지 못했습니다. 토큰 인증/유료 호출/운영 DB 접근도 하지 않았습니다. 결과와 소스 해시는 docs/evidence/zrok-startup-pass1/2.json에 보존합니다. 이 시험을 실제 PC 자동 실행 성공으로 표현하지 않습니다.


## URS·고정 주소 부팅 시작 누락 점검과 복구 보완

- 공개 주소에서 현재 HTTP200/URS 로그인 마크업을 확인했지만 PC 예약 작업/로그인 전 부팅 성공은 미확인입니다. 수동 zrok 재연결을 자동 실행 완료로 간주하지 않습니다.
- URS Start/Status 준비 실패의 성공 종료를 exit1로 수정하고 HTTP200+URS 마크업을 요구합니다. zrok Start는 소유/실행 경로를 검증한 기존 컨트롤러를 통해 정지 표시 해제와 활성화/준비 확인을 수행합니다. 정상 기존 서버는 재시작하지 않습니다.
- PS7 모의 핵심 로직 두 차례 통과, 실제 Windows 부팅/ACL/스케줄러/네트워크는 미확인. 유료 호출/운영 DB 변경 없음. PC에는 같은 버전의 host/helper/zrok을 받아 Repair 성공 후 Install을 실행하며 로그인 전 휴대폰 데이터 시험이 남아 있습니다.
- 삭제한 기능/파일은 없습니다. ngrok/임시 Cloudflare/수동 공유/과거 설치 임시 자료는 용도·자동 연결 성공 확인 후 정리 후보이며 DB/백업/인증/Python/Chromium/LibreOffice는 보존합니다. [상세](startup-audit.md).

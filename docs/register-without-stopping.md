# 자동 작업 조회 없음: 현재 서버를 유지하며 부팅 등록

사용자 결과는 localhost8795 HTTP200이고 Get-ScheduledTask 전체에서 URS*가 출력되지 않았습니다. 이는 해당 조회에서 작업을 확인하지 못한 것이며 현재 Python 서버의 실행 주체나 관리자 권한 가시성을 확정하는 자료는 아닙니다. 수동 서버가 동작한다고 부팅 등록이 된 것으로 간주하지 않습니다.

WINDOWS-AUTOSTART.ps1에 Register를 추가했습니다. 기존 설치·소유 marker·데이터/Python/Chromium 위치를 확인하고 부팅20초/LocalService/실행제한0/중복금지/실패재시작 작업을 저장·재조회합니다. 현재 포트의 서버를 종료하거나 새 서버를 중복 실행하지 않습니다. 기존 소유 작업이 이미 실행 중이면 현재 실행을 유지합니다. 두 Register 종료 경로에서 부팅을 재활성화하고 오래된 stop.requested만 제거해 다음 부팅이 이전 종료 요청 때문에 바로 끝나지 않도록 합니다. DB·보고서·계정·작업 기록은 바꾸지 않습니다.

사용자 PC에서 같은 고정 소스의 WINDOWS-AUTOSTART.ps1/windows_always_on.py/WINDOWS-ZROK.ps1을 한 임시 폴더에 받고 Register 성공 후 기존 WINDOWS-ZROK Install을 실행합니다. 기존 계정 인증·예약 이름을 사용하며 새 토큰을 받거나 방화벽을 열지 않습니다. 기존 수동 외부 share가 있으면 그 창만 Ctrl+C를 누르도록 안내하며 현재 URS 본체는 유지합니다. 외부 작업은 현재 localhost 서버에 연결하고 이후 부팅에는 새로 등록한 URS 작업이 서버를 켭니다. 등록과 현재 HTTP 확인을 실제 로그인 전 부팅 성공으로 표현하지 않습니다.

시험: 두 집중 PowerShell7 모의 검사에서 실제 등록 함수의 저장된 action/boot20/LocalService/무제한/재시작/중복금지, 단일 역슬래시 root 경로, 잘못된 principal 거부와 Register 분기의 시작/종료 없는 조기 반환을 확인하고 기존 zrok 핵심 함수 검사를 재사용했습니다. 그 뒤 발견한 오래된 정지 표시 문제를 좁은 추가 검사로 검증했습니다(실제 helper, 임시 파일 제거/다른 문서 보존/반복 실행/작업활성화, Start/Stop 금지 스텁). 두 초기 통과의 소스 지문과 추가 수정 후 지문을 따로 보존하며 최종 파일로 같은 전체 시험을 다시 돌렸다고 주장하지 않습니다.

결과: docs/evidence/register-only-pass1/2.json, register-stop-marker.json. 실제 Windows/UAC/ACL/스케줄러·agent/부팅은 여전히 미확인, 운영 자료 변경0·유료 호출0입니다. 기존 절전 설정은 Register에서 변경하지 않습니다.

# Windows 실행기와 실제 서버 PID가 다른 경우의 준비 확인

## 사용자 기록에서 확인된 것

같은 현재 instance의 status는 starting인데 bound receipt의 서버 PID가 실제 8795 리스너 PID와 일치했습니다. 따라서 포트 바인딩 이후에도 감독의 ready 전환이 실패한 상황입니다. 이전의 외부 URS HTTP200과도 일치합니다. 자료만으로 감독이 잡은 Popen launcher PID 자체를 직접 읽은 것은 아니므로 개별 Windows 프로세스 트리를 검사했다고 표현하지 않습니다.

코드에는 bound.pid == child.pid를 필수로 요구하는 결함이 있었습니다. Windows venv 실행기는 실제 Python worker와 별도 PID로 남을 수 있습니다. 이전 Linux 단일 프로세스 시험과 Windows 스텁은 이 차이를 놓쳤습니다. 이번에는 별도 실제 redirector 프로세스가 실제 worker를 실행하는 구조로 재현했습니다. 직접 Windows 실행을 수행했다고 표현하지 않습니다.

## 수정

- 감독은 보호된 bound receipt의 새 instance 일치, 요청 포트 일치, 양의 정수 worker PID와 실제 로컬 URS HTTP를 확인합니다. 실행기 PID와 서버 PID의 동일 여부는 요구하지 않습니다.
- ready.child_pid는 실제 서버 PID이고 launcher_pid는 별도로 기록합니다. starting에서도 launcher_pid를 기록해 미래 진단에서 둘을 구분합니다. 오래된 instance/다른 포트/유효하지 않은 PID는 거부합니다. 정상 종료·코드 갱신·시작 차단/유료 재시도 금지는 유지합니다.
- 업데이트는 준비 상태뿐 아니라 현재 새 instance의 bound receipt, 실제 포트 소유 PID, URS HTTP도 대조합니다. 이전 감독으로 복구해 starting이 남은 경우도 이 독립 증거가 모두 맞을 때만 실제 서버 응답을 확인한 것으로 표시하며 status 파일을 임의 ready로 고치지 않습니다. blocked/stopping·다른 instance·다른 PID는 정상으로 처리하지 않습니다.
- 루프백 HTTP 확인은 회사/시스템 기본 프록시를 거치지 않도록 해당 요청에만 Proxy=null을 사용합니다. 외부 HTTPS 요청의 기존 프록시/인증서 정책은 바꾸지 않습니다. 도우미가 실제 서버와 다른 프록시 응답을 비교하지 않도록 한 것입니다.
- 놓쳤던 배포 범위도 보완했습니다. 앱 파일만 바꿔서는 실행 중인 별도 URS-Host 감독 코드가 바뀌지 않습니다. docs/sharing-patch.json의 명시적 host_files 한 개(windows_always_on.py)를 같은 고정 소스에서 받고 이전/새 해시를 검사합니다. 실제 정상 종료 후 웹 코드와 감독 코드를 각각 올바른 설치 폴더에 백업·교체합니다. 새 시작 실패 시 양쪽 코드를 함께 복구하며 DB를 과거 백업으로 덮어쓰지 않습니다. 임의 호스트 경로/다른 프로그램/credentials는 패치하지 않습니다.

이 새 업데이트는 이전 ID 재사용 수정과 감독 수정 모두를 포함합니다. 별도 삭제/재생성·추가 유료 호출·토큰 재입력 없이 적용합니다. 현재 정상 서버를 억지 ready로 표시하거나 테스트만 통과시키는 방식이 아닙니다. root/current owner 검사·LocalService 권한·데이터 보존 정책을 유지합니다.

## 검증 범위

두 차례 관련 Python10개가 통과했습니다. 별도 실제 launcher→worker→실제 로컬 HTTP→ready→정상 종료, worker/launcher PID 불일치, 기존 재시작/중지/시작 차단/DB 보존을 포함합니다. 실제 PowerShell .NET HTTP를 망가진 프로세스 기본 프록시와 함께 실행해 루프백 URS 검출과 비URS 응답 거부를 확인했습니다. 사용자 PC의 프록시를 읽거나 변경한 것이 아닙니다.

두 PowerShell 집중 검사에서는 앱+감독 파일 staging/백업/교체/복구, old starting receipt의 독립 검증, 동일 패치 무중단, 실패별 원복·서버 재시작, 기존 외부 연결 보존을 임시 파일과 스케줄러/포트/CLI 스텁으로 확인했습니다. 최종 BOM/ParamBlock·실제 안전 -File 사전 중단5개도 통과했습니다. 실제 Windows5.1/UAC/스케줄러/운영 적용/로그인 전 부팅은 여전히 별도 확인입니다. 원래 계정 재사용 회귀 결과는 재사용하며 그 전체를 다시 실행했다고 표현하지 않습니다.

근거: docs/evidence/launcher-ready-pass1/2-*.txt, launcher-ready-validation.json. 유료 API0·운영 자료 변경0입니다.

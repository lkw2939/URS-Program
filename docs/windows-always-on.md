# Windows 로그인 전 URS 자동 실행

사용자는 PC 이전 설치 후 ‘계정·문서 복원 완료’와 `127.0.0.1:8795 HTTP 200` 로그를 제공했습니다. 아래는 그 PC에서 추가하는 자동 실행 단계입니다. 기존 Codespaces 서버·DB를 변경하지 않습니다. 외부 접속 주소도 자동으로 바뀌지 않습니다.

## 설치

최신 소스의 `WINDOWS-AUTOSTART.ps1`와 `windows_always_on.py`를 같은 폴더에 둡니다. PowerShell에서 실행합니다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\WINDOWS-AUTOSTART.ps1
```

이 Bypass는 해당 PowerShell 프로세스에만 적용하며 시스템의 실행 정책을 영구 변경하지 않습니다. 관리자 승인 창이 나오면 확인합니다. 관리자 계정 권한이 없는 PC에서는 PC 관리자의 승인이 필요합니다. Windows 비밀번호/PIN을 채팅에 입력하지 않습니다.

윈도우 내장 **LocalService(S-1-5-19)** 계정으로 작업을 등록합니다. 사용자 Windows 암호를 저장하거나 새 Windows 계정을 만들지 않습니다. **설치 스크립트만 관리자 권한**을 사용하고 웹서버는 제한된 서비스 계정으로 실행합니다. 앱·Python·Chromium은 읽기/실행, 앱 `.runtime`과 호스트 런타임은 수정 권한을 추가합니다. 사용자 프로필 전체에 권한을 주거나 SYSTEM/관리자 웹서버로 우회하지 않습니다. 프로그램에 필요한 기존 `.env` 읽기도 앱 폴더 권한에 포함됩니다. 파일 내용은 출력하지 않습니다.

작업 이름은 루트 작업 폴더의 `URS-Web-8795`입니다. 부팅 후 20초 지연, 로그인 불필요, 실행 시간 제한 없음, 작업 오류 시 1분 간격 재시작, 중복 실행 금지로 등록합니다. 같은 이름의 다른 작업은 덮어쓰거나 종료하지 않습니다. 등록된 계정·실행 시간 제한을 다시 읽어 확인하고, 자기 worker의 포트 바인딩 기록+Chromium 실행+로컬 HTTP 200이 확인돼야 실행 확인 메시지를 보여줍니다. 다른 수동 서버의 HTTP 200만으로 성공을 표시하지 않습니다.

도우미가 요청하면 **진행 중인 보고서/검증 작업이 없을 때만**, 기존 수동 URS 창에서 Ctrl+C로 종료하고 안내 창의 확인을 누릅니다. 임의 포트 프로세스를 자동으로 종료하지 않습니다. 전원 연결 중 절전을 해제할지는 별도 질문합니다. 동의한 경우에만 AC 절전 시간을 0으로 바꾸고 이전 조회 결과를 호스트 runtime/sleep-before.txt에 보존합니다. 화면 꺼짐과 배터리 설정은 바꾸지 않습니다.

파일은 `%LOCALAPPDATA%\URS-Host`에 고정 보관되며 다운로드한 임시 폴더를 지워도 작업 실행 파일은 유지됩니다. 설치 앱은 기존 `%LOCALAPPDATA%\URS-Program`을 그대로 사용합니다. DB 복원·계정 생성·유료 API 호출·보고서 재생성을 하지 않습니다.

## 켜기·끄기·상태

본인 PC의 PowerShell에서 다음 중 하나를 사용합니다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\URS-Host\WINDOWS-AUTOSTART.ps1" -Action Start
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\URS-Host\WINDOWS-AUTOSTART.ps1" -Action Stop
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\URS-Host\WINDOWS-AUTOSTART.ps1" -Action Status
```

Stop은 다음 부팅의 자동 시작부터 해제하고, worker에 종료를 요청합니다. 새 쓰기는 받지 않고 이미 접수한 보고서·검증·CSS 작업이 끝날 때까지 기다립니다. 강제 시간 제한/프로세스 강제 종료는 없습니다. Start로 다시 켜기 전까지 꺼진 상태를 유지합니다. 실행 로그는 `%LOCALAPPDATA%\URS-Host\runtime\server.log`, 상태는 같은 폴더의 status.json입니다. 기존 수동 실행 창은 이 제어 대상이 아닙니다.

로컬에서 받은 코드 패치는 기존 서버의 작업 대기 후 재시작 경로를 사용합니다. GitHub 자동 pull이나 유료 요청 자동 재시도는 하지 않습니다.

## 확인 범위와 남은 단계

- 두 차례의 Linux 시험에서 host 6개+이전 회귀 8개가 통과했습니다. 실제 로컬 worker 실행→HTTP 200→합성 유휴 worker 종료→새 PID 재시작→정상 종료와 상태 기록, 임시 DB/계정/문서 보존을 확인했습니다.
- **Windows PowerShell/CIM/ACL/LocalService의 Session 0 Chromium 실행과 실제 PC 부팅 시험은 미확인**입니다. 이 기록은 Windows 자동 실행 설치 성공 증거가 아닙니다. Windows 도우미와 재부팅 시험의 실제 출력이 필요합니다.
- PC 전원·인터넷이 있어야 합니다. 전원 꺼짐/절전/인터넷 중단 중에는 외부에서 접속할 수 없습니다. Windows 업데이트 재부팅 후 작업이 다시 시작되는지는 실제 확인이 필요합니다.
- **외부 접속 주소 연결은 별도 미완료**입니다. 현재 Codespaces 주소가 이 PC로 자동 연결되지 않습니다. 로컬 실행 확인과 외부 서비스 동작을 구분해야 합니다.

공식 작업 설정 참고: https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset

## AppData lstat EPERM 수정 및 기존 설치 복구

사용자 PC 로그에서 Node 드라이버가 개인 AppData 상위 폴더를 lstat하다 EPERM으로 종료하는 것을 확인했습니다. 앱·Python 폴더만 RX로 허용해도 Node realpath가 검사하는 상위 경로의 속성 읽기 권한은 생기지 않았습니다. 기존 설치 도우미의 누락입니다.

최신 WINDOWS-AUTOSTART.ps1과 windows_always_on.py를 같은 폴더에 받은 뒤 `-Action Repair`로 실행합니다. 복구는 기존 소유 작업을 확인하고, 실행 중이면 종료 요청 후 기존 작업이 끝날 때까지 기다립니다. 앱·DB를 다시 설치하거나 백업에서 덮어쓰지 않습니다. 기존 절전 선택도 유지합니다. 설치된 호스트 제어 코드와 경로 권한을 보완한 후 Start로 이어집니다.

상위 경로 각각에 LocalService(S-1-5-19)의 RA/REA/X/S만 추가합니다. 부모 폴더 하나씩의 속성 읽기·경로 통과 권한이며 /T, (OI), (CI), RD(내용 읽기/목록), 쓰기 또는 전체 제어 권한을 주지 않습니다. 앱·Python·브라우저 및 실제 URS 데이터 런타임에는 원래의 필요한 실행/쓰기 권한을 유지합니다. 개인 사용자 폴더 전체를 재귀적으로 공개하는 수정이 아닙니다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\WINDOWS-AUTOSTART.ps1 -Action Repair
```

브라우저 시작 점검 실패는 78번 종료 코드와 stage/instance/reason으로 기록합니다. 이 오류는 호스트가 blocked로 남기고 정상 종료하므로 스케줄러/호스트가 같은 실패를 계속 재시도하지 않습니다. 재시도는 복구 후 Start 같은 명시적 동작으로 합니다. 이미 정상 실행한 서버의 예기치 않은 종료나 로컬 패치 재시작은 기존 복구 동작을 유지합니다. Windows 바이트 범위 잠금 전에 잠긴 첫 바이트를 읽지 않도록 초기화도 바꿨습니다.

수정의 1차 검사는 Python 16개를 통과했지만 Linux PowerShell 검사 도구가 읽기 전용 HOME 캐시에 쓰려다 실행되지 못했습니다. 검사 도구의 XDG 캐시/설정/데이터 경로를 /tmp로 지정한 뒤 최종 2차에서 Python 16개와 Microsoft PowerShell 7.4.7의 전체 스크립트 구문 파싱·실제 메타데이터 함수 호출 검사가 통과했습니다. ACL 명령은 스텁으로 캡처해 AppData 포함·중복 제거·비재귀·비상속·정확한 권한·실패 즉시 중단을 확인했습니다. Windows 5.1/CIM/실제 ACL 및 Session0 동작은 사용자 PC의 복구 결과를 기다립니다. 이 검사를 실제 Windows에서 권한 문제가 해소됐다는 증거로 사용하지 않습니다.

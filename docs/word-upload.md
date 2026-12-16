# Word 원본 등록

등록 화면의 **고객 원본 PDF · Word**에서 `.pdf`, `.docx`, `.doc`를 선택합니다. 최대 20MB이며 암호가 없는 파일을 사용합니다. Excel, PowerPoint, HWP는 이번 지원에 포함하지 않습니다.

Word는 서버의 LibreOffice Writer로 PDF로 변환합니다. 원래 Word 바이트·파일명·해시는 `word_sources`에 불변 보관하고, 변환 PDF는 기존 `documents` 저장 계약으로 보관합니다. Word 원본과 변환 PDF를 각각 내려받을 수 있습니다. 원래 PDF 등록의 바이트·기존 문서·보고서·프롬프트는 변경하지 않습니다. 쪽번호와 사진·도면 영역은 변환 PDF 기준이며, Word의 글꼴/페이지 배치는 변환 환경에 따라 달라질 수 있습니다.

Terra에는 Word의 텍스트를 따로 추출해 보내지 않고, 변환 PDF와 기존 저장 프롬프트를 기존 보고서 생성 경로로 전달합니다. 사진·도면은 같은 PDF에서 가져와 최종 HTML의 이미지 자리에 연결합니다. Word 변환 자체에는 유료 API를 쓰지 않습니다. 보고서 생성 버튼의 기존 비용/호출 정책은 유지합니다.

## 서버 설치

새 Codespace는 `.devcontainer/devcontainer.json`의 생성 명령에서 `libreoffice-writer`와 `fonts-noto-cjk`를 설치합니다. 이미 만들어진 Linux/Codespace에는 관리자가 한 번 다음을 실행합니다.

```sh
sudo apt-get update && sudo apt-get install -y --no-install-recommends libreoffice-writer fonts-noto-cjk
```

자동 패치 재시작은 패키지를 임의 설치하지 않습니다. 파일 선택은 도구 설치 여부와 관계없이 항상 PDF·Word(.docx, .doc)를 표시합니다. 도구가 없는 서버는 Word 등록에 LibreOffice가 필요하다고 안내하며, 선택한 Word를 등록하면 구체적인 오류를 표시하고 기존 파일은 그대로 둡니다. 설치 후 새로고침하면 같은 선택 화면에서 Word를 등록할 수 있습니다. 기존 서버의 패키지 설치·운영 배포는 직접 확인 전까지 미확인입니다.

## 저장/실패/권한

- 변환은 격리된 임시 디렉터리·프로필을 사용하며 최장 120초입니다. 이 값은 로컬 Word 변환 제한이며 OpenAI 응답 대기 정책을 바꾸지 않습니다.
- 변환이 실패하거나 유효한 PDF가 아니면 문서/작업/Word 원본을 부분 등록하지 않습니다. 실패 이유를 등록 화면에 표시합니다.
- Word 원본 다운로드에도 해당 문서 소유권과 원본 해시 검사를 적용합니다. DB의 Word 원본 업데이트/삭제는 트리거로 막으며 백업/복구에도 포함합니다.
- 문서 이름은 표시용이며 파일 경로로 사용하지 않습니다. 한글 다운로드 이름은 UTF-8 Content-Disposition으로 전달합니다.

## 검증 범위

`test_word_source.py`는 실제 로컬 `.docx`/구형 `.doc` 변환, 표의 수치·사진 유지, Word 원본 불변/권한/재시작/백업 복구, 기존 PDF 동일성, 형식 오류/도구 없음/시간 초과/실패 시 부분 등록 방지를 검사합니다.

`browser_word_upload.py`는 실제 단계 UI에서 로그인 → Word 등록 → 한글 이름 Word 원본 다운로드 → 유료 API 없는 모의 보고서 생성 → 최종 HTML 열람 → 다운로드 바이트 동일성 → 오프라인 브라우저에 같은 HTML 로드와 사진 표시를 확인합니다. 원본 사진의 빨간 픽셀도 검사하며, 도구 없는 서버에서도 실제 파일 선택 이벤트의 필터에 PDF·DOCX·DOC가 남는지, Word가 선택되는지, 등록 실패 이유가 화면에 표시되고 기존 보고서가 보존되는지 확인합니다. PDF만 나열하는 이전 서버 메타데이터에서도 Word 선택과 정상 등록이 되는지 검사합니다. 시험용 Word/PDF와 모의 Terra 응답만 사용합니다. 실제 고객 Word 변환 품질이나 운영 서버 배포를 인증한 결과는 아닙니다.

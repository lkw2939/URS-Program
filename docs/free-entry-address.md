# 무료 접속 주소 선택

현재 운영 주소는 GitHub Codespaces의 자동 생성 포트 주소입니다. Codespace 표시 이름을 바꿔도 영구 이름과 포트 접속 주소는 바뀌지 않습니다. 코드 패치만으로 `woodo-urs.com` 같은 주소를 발급하거나 Codespaces 주소를 교체할 수 없습니다.

가장 적은 변경으로 해결하려면 무료 정적 웹 호스팅이나 주소 단축 서비스에서 **접속용 짧은 주소 → 현재 URS 주소**로 이동시키면 됩니다. 서버·DB·로그인 기능은 그대로 유지합니다. 단축 주소는 접속 입구이며 이동 후 주소창에는 기존 Codespaces 주소가 표시됩니다. 서버가 중지되거나 GitHub의 포트 권한으로 막힌 경우까지 해결하는 기능은 아닙니다.

GitHub Pages는 GitHub Free의 공개 저장소에서 무료이며 프로젝트 주소는 `https://사용자명.github.io/저장소명/` 형식입니다. 예를 들어 별도의 `urs` 공개 저장소를 만들고 이동 페이지만 게시한다면 `https://lkw2939.github.io/urs/`처럼 사용할 수 있습니다. **이 주소는 구성 예시이며 현재 발급·게시·동작 확인한 주소가 아닙니다.** 고객 문서·DB·비밀번호·API 키를 공개 저장소에 넣지 않습니다. 기존 저장소를 공개로 바꾸거나 앱을 정적 페이지로 옮기는 작업도 이번에 하지 않았습니다.

주소창에서도 짧은 주소를 계속 유지하려면 별도 호스팅/터널 또는 보유 도메인 연결이 필요합니다. ngrok 무료 플랜은 자동 지정 고정 dev 도메인을 제공하지만 이름을 직접 고를 수 없고 사용량 한도 및 안내 페이지가 있습니다. Codespaces가 꺼지면 그 위의 앱도 꺼지는 점은 같습니다. 도메인 구매/호스팅 이전/터널 공개는 이번에 실행하지 않았습니다.

공식 확인 출처:

- https://docs.github.com/en/codespaces/customizing-your-codespace/renaming-a-codespace
- https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace
- https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages
- https://ngrok.com/docs/pricing-limits/free-plan-limits

# AI 생활혜택 v3.0 설치 및 운영 매뉴얼

## 1. PC에서 먼저 확인
ZIP을 압축 해제하고 public/index.html을 더블 클릭하면 계산기와 공식 링크를 이용할 수 있습니다. file://에서는 PWA 설치 및 상태 조회가 제한됩니다. Python이 설치되어 있다면 압축 해제 폴더에서 `python -m http.server 8000 --directory public` 실행 후 http://localhost:8000 접속. 종료는 Ctrl+C.

## 2. GitHub 등록
1. https://github.com 에 로그인 → New repository.
2. 이름 `ai-life-benefit`, Private 권장, main 브랜치. 기존 앱을 덮어쓰지 않도록 새 저장소 사용.
3. 압축 해제한 루트의 public, scripts, .github, PLAN.md, README.md를 그대로 올립니다. ZIP 자체를 올리지 않습니다. 웹 업로드에서 .github가 빠지면 Create new file로 `.github/workflows/check.yml` 경로를 만들어 내용을 붙여넣습니다.
4. GitHub Desktop 사용 시 로컬 폴더를 저장소로 등록해 commit/push 할 수도 있습니다.
5. Actions → Daily prototype check → Run workflow. 필요시 Settings → Actions → General에서 워크플로 쓰기 권한 허용. 조직 정책이 막으면 관리자 확인. 실행 로그와 public/status.json 확인. 매일 06:00 KST 예약 실행은 GitHub 지연 가능.

## 3. Cloudflare Pages 공개
https://dash.cloudflare.com 가입/로그인 → Workers & Pages → Pages 프로젝트 생성 → Git 저장소 연결 → ai-life-benefit 선택. UI 명칭은 변경될 수 있습니다.
Production branch: main / Framework: None / Build command: 비움 / Build output directory: public / Root directory: 기본값. 배포 후 제공되는 pages.dev 주소 확인. GitHub Pages는 상업적 서비스 용도 제한이 있어 소스 저장소로만 사용합니다. Cloudflare 무료 한도 및 약관 확인. 결제정보가 필요한 유료 기능은 선택하지 않습니다.

## 4. 스마트폰 설치
갤럭시 Chrome: HTTPS 주소 접속 → 메뉴 → 앱 설치 또는 홈 화면에 추가. 아이폰 Safari: 공유 → 홈 화면에 추가. PC Chrome/Edge: 주소창 설치 아이콘 또는 메뉴. 메뉴가 안 보이면 HTTPS, manifest, service worker 등록 확인. 처음 온라인 접속 후 오프라인 재접속 시험. 공식 사이트 링크는 인터넷 필요.

## 5. 점검
생활비 200만원→180만원: 연 240만원. 생필품 6000원/500g vs 9000원/1000g: B 저렴. 주유 1500km/12km/L, 100원 차이: 월 12500원. 세금 100만원×15%: 15만원(가정). 보험 월 3만원 차이: 연 36만원. 전기 8만원·가스 7만원 각각 10%: 월 15000원. 저장 정보 삭제 버튼으로 연간 목표 초기화. 지원정보는 공식 링크이며 실시간 자격판정 아님.

## 6. 자동화 및 API 준비
현재 자동화는 파일·문법 점검과 상태 갱신뿐입니다. data.go.kr에서 필요한 API를 검색하고 활용신청 및 상업적 사용 조건 확인. API별 인증키는 Settings → Secrets and variables → Actions에 등록(키 이름은 수집기 구현 시 확정). 키를 index.html에 넣지 마세요. 다음 개발에서 API 명세에 맞는 수집기와 실패 처리 구현. 실제 API 연동 전 예시를 실시간 정보로 표시하지 않습니다.

## 7. 수정·복구
index.html 수정 후 commit/push → Cloudflare 자동 배포 확인. service worker 캐시 버전을 변경하고 브라우저 새로고침. 문제가 있으면 GitHub 이전 commit 복원 또는 Cloudflare 이전 배포로 롤백. 무료 한도 초과·API 오류·법령 변경은 수동 확인. 광고·결제 미연동.

## 8. V3.0 디자인 파일 및 업그레이드
DESIGN.yaml은 디자인 지침이며 실행에 필요한 설정 파일은 아닙니다. public/logo.svg 및 PNG 아이콘은 브랜드 자산입니다. 기존 저장소를 갱신하는 경우 먼저 백업하고 public 전체와 scripts, .github, 문서를 교체하세요. 동일 주소에서는 기존 절약 목표를 유지합니다. 새 주소에서는 저장 정보가 자동 이전되지 않습니다. 새 캐시 버전은 life365-v3입니다. 기존 앱이 보이면 모든 앱 창을 닫고 다시 접속하세요.

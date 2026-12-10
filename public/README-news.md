# V5.3.0 카드뉴스 운영
public 폴더에 index.html, sw.js, news.json 업로드. 기존 파일은 삭제하지 않습니다.
news.json의 articles 배열에 고유 id, category, title, summary, date(YYYY-MM-DD), status(published 또는 draft), type, sources(이름과 HTTPS URL 쌍 배열), slides(제목과 본문 쌍 배열)를 추가합니다. 기존 항목을 보존하세요.
주 1~3건 작성 후 공식 출처, 시행일, 계산 가정 검수 및 승인 후 published로 변경합니다. 미래 날짜와 draft는 목록에 표시되지 않습니다. JSON을 커밋하면 기존 GitHub Pages 배포를 통해 반영됩니다. 자동 수집 및 AI 생성 작업은 아직 설정하지 않았습니다.

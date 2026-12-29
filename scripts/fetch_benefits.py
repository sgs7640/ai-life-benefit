import os
import json
import pathlib
import datetime
import urllib.request
import urllib.parse

API_KEY = os.environ["DATA_GO_KR_API_KEY"]
URL = "https://api.odcloud.kr/api/gov24/v3/serviceList"

all_data = []
page = 1

while True:
    params = urllib.parse.urlencode({
        "page": page,
        "perPage": 100,
        "returnType": "JSON",
        "serviceKey": API_KEY
    })

    with urllib.request.urlopen(
        URL + "?" + params, timeout=60
    ) as response:
        result = json.load(response)

    rows = result["data"]
    total = result["totalCount"]

    all_data.extend(rows)

    print(f"Page {page}: {len(all_data)}/{total}")

    if len(all_data) >= total:
        break

    if not rows:
        raise RuntimeError("Incomplete API data")

    page += 1

if not all_data:
    raise RuntimeError("No benefit data")

output = pathlib.Path("public/data/benefits.json")
output.parent.mkdir(parents=True, exist_ok=True)

payload = {
    "source": "행정안전부 공공서비스 정보",
    "updated_at": datetime.datetime.now(
        datetime.timezone.utc
    ).isoformat(),
    "totalCount": len(all_data),
    "data": all_data
}

output.write_text(
    json.dumps(payload, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(f"SUCCESS: {len(all_data)} benefits saved")

# 머플뉴스 최신 뉴스 RSS 갱신 — public/news.json(articles 보존 + items/updatedAt/sources/deadlines)
# 별도 워크플로 수정 없이 이 빌드 단계에서 함께 실행된다. 뉴스 수집이 실패해도 배포는 계속한다.
try:
    import pathlib
    import subprocess
    import sys

    news_script = pathlib.Path(__file__).resolve().parent / "fetch_news.py"
    result = subprocess.run([sys.executable, str(news_script)], timeout=420)
    if result.returncode != 0:
        print(f"WARN: fetch_news.py exited with {result.returncode}; keeping existing news.json")
except Exception as exc:  # noqa: BLE001
    print(f"WARN: news fetch skipped: {exc}")

# 머플 '모으다 > 생활 재테크 추천 영상' 자동 갱신 — public/data/finance-videos.json
# 별도 워크플로 수정 없이 이 빌드 단계에서 함께 실행된다. 실패해도 배포는 계속한다(기존 JSON 유지).
try:
    import pathlib
    import subprocess
    import sys

    fin_script = pathlib.Path(__file__).resolve().parent / "fetch_finance_videos.py"
    result = subprocess.run([sys.executable, str(fin_script)], timeout=180)
    if result.returncode != 0:
        print(
            f"WARN: fetch_finance_videos.py exited with {result.returncode}; "
            "keeping existing finance-videos.json"
        )
except Exception as exc:  # noqa: BLE001
    print(f"WARN: finance videos fetch skipped: {exc}")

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

import os
import json
import math
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timezone, timedelta

API_KEY = os.environ.get("OPINET_API_KEY", "").strip()

if not API_KEY:
    raise SystemExit("OPINET_API_KEY is missing")

BASE = "https://www.opinet.co.kr/api/"

def fetch(endpoint):
    params = urllib.parse.urlencode({
        "certkey": API_KEY,
        "out": "json"
    })

    try:
        url = BASE + endpoint + "?" + params

        with urllib.request.urlopen(
            url, timeout=30
        ) as response:
            data = json.load(response)

        rows = data["RESULT"]["OIL"]

        if not isinstance(rows, list) or not rows:
            raise ValueError("Empty data")

        for row in rows:
            price = float(row["PRICE"])
            if not math.isfinite(price):
                raise ValueError("Invalid price")

        return rows

    except Exception:
        raise SystemExit(
            "OPINET API failed: " + endpoint
        ) from None

national = fetch("avgAllPrice.do")
regional = fetch("avgSidoPrice.do")

kst = timezone(timedelta(hours=9))

result = {
    "source": "한국석유공사 오피넷",
    "source_url": "https://www.opinet.co.kr",
    "updated_at": datetime.now(kst).isoformat(),
    "national": national,
    "regional": regional
}

path = (
    Path(__file__).resolve().parents[1]
    / "public/data/opinet.json"
)

path.parent.mkdir(parents=True, exist_ok=True)

temp = path.with_suffix(".tmp")

temp.write_text(
    json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

temp.replace(path)

print("OPINET update successful")
print("National:", len(national))
print("Regional:", len(regional))

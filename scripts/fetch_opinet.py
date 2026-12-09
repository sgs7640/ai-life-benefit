import os
import json
import math
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta

KEY = os.environ.get("OPINET_API_KEY", "").strip()

if not KEY:
    raise SystemExit("API KEY is missing")

BASE = "https://www.opinet.co.kr/api/"

def fetch(endpoint):
    for param in ("certkey", "code"):
        query = urllib.parse.urlencode({
            param: KEY,
            "out": "xml"
        })

        try:
            req = urllib.request.Request(
                BASE + endpoint + "?" + query,
                headers={
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/xml"
                }
            )

            with urllib.request.urlopen(
                req, timeout=30
            ) as response:
                raw = response.read()

            root = ET.fromstring(raw)

            rows = [
                {c.tag: c.text for c in oil}
                for oil in root.findall(".//OIL")
            ]

            if not rows:
                raise ValueError("No OIL records")

            for row in rows:
                if not math.isfinite(float(row["PRICE"])):
                    raise ValueError("Invalid price")

            print(endpoint, param, "OK", len(rows))
            return rows

        except urllib.error.HTTPError as e:
            print(endpoint, param, "HTTP", e.code)

        except urllib.error.URLError as e:
            print(endpoint, param, "Network error",
                  type(e.reason).__name__)

        except ET.ParseError:
            print(endpoint, param, "Invalid XML")

        except Exception as e:
            print(endpoint, param, type(e).__name__)

    raise SystemExit("OPINET API request failed")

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
    json.dumps(result, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
temp.replace(path)

print("OPINET update successful")
print("National:", len(national))
print("Regional:", len(regional))

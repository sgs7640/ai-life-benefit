#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""머플 '머니톡톡 > 추천 영상' 시돈시 1줄 자동 갱신 (2027-01-01, mp901).

매일 06:00 KST 배포 빌드(static.yml → scripts/fetch_benefits.py)에서 함께 실행된다.
- @sidonshi YouTube 공개 Atom 피드(videos.xml)에서 최신 영상 목록을 읽는다.
- 머플(경제·재테크·3주 앱 제작기) 관련 영상만 남긴다 — 한플(한우·경락·출하) 전용 영상과
  풍경·여행·음악 영상은 제외한다.
- 각 후보는 YouTube oEmbed(HTTP 200 · author_name '시돈시')와 썸네일(HTTP 200)로
  실제 공개 상태를 확인한 뒤에만 넣는다.
- 공개시각(publishedAt) 최신순 최대 10개(MAX_ITEMS) → public/data/sidonshi-videos.json 의 items.
  (홈 시돈시 카드(최신 4개)는 기존 mp888 스크립트가 items 앞에서부터 4개만 사용한다.)
- tiktok 배열·maxSlides·channel 등 다른 필드는 보존한다.
- 실패하거나 통과 영상이 0개면 기존 JSON을 그대로 두고 0으로 종료한다(배포 계속).
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

KST = dt.timezone(dt.timedelta(hours=9))
ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT_DIR / "public" / "data" / "sidonshi-videos.json"
CHANNEL_ID = "UCAjKdfbbP2-T78bZzCLO_JA"  # https://www.youtube.com/@sidonshi
CHANNEL_NAME = "시돈시"
MAX_ITEMS = 10
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# 허용: 머플·재테크·3주 앱 제작기 관련
ALLOW = re.compile(
    r"경제|증시|전망|결산|코스피|코스닥|주가|주식|ETF|재테크|투자|코딩|앱\s*제작|앱\s*만들|앱\s*\d|"
    r"머니플러스|머플|환율|금리|물가|배당|분배금|레버리지|세금|절세|연금|ISA|IRP|노후|퇴직|"
    r"월급|시돈시\s*2026|인컴|복리",
    re.I,
)
# 제외: 한플(한우) 전용 · 풍경/여행/음악 영상
BLOCK = re.compile(
    r"한우|한우플러스|경락|경매|거세|출하|사료|농가|송아지|축산물|정액|교배|활용법|kg당|비육|도축|"
    r"풍경|여행|바다|바닷|가을|봄꽃|벚꽃|노을|일출|일몰|축제|드론쇼|브이로그|직캠|노래|자작곡|"
    r"힐링|산책|캠핑|호수공원|날씨",
    re.I,
)


def log(msg: str) -> None:
    print(msg, flush=True)


def fetch(url: str, timeout: int = 25, accept_lang: bool = False) -> bytes:
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if accept_lang:
        headers["Accept-Language"] = "ko-KR,ko;q=0.9"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_atom(channel_id: str) -> list[dict]:
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + urllib.parse.quote(channel_id)
    raw = fetch(url)
    if b"<feed" not in raw[:400]:
        raise ValueError("not atom feed")
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(raw)
    out: list[dict] = []
    for e in root.findall("a:entry", ns):
        vid = (e.findtext("yt:videoId", default="", namespaces=ns) or "").strip()
        title = (e.findtext("a:title", default="", namespaces=ns) or "").strip()
        pub = (e.findtext("a:published", default="", namespaces=ns) or "").strip()
        link = (e.find("a:link", ns).attrib.get("href") if e.find("a:link", ns) is not None else "") or ""
        if not vid or not title:
            continue
        try:
            when = dt.datetime.fromisoformat(pub.replace("Z", "+00:00")).astimezone(KST)
        except Exception:
            continue
        out.append({"id": vid, "title": title, "when": when, "url": link})
    if not out:
        raise ValueError("empty atom feed")
    out.sort(key=lambda x: x["when"], reverse=True)
    return out


def oembed(video_id: str) -> dict | None:
    url = (
        "https://www.youtube.com/oembed?url="
        + urllib.parse.quote("https://www.youtube.com/watch?v=" + video_id, safe="")
        + "&format=json"
    )
    try:
        raw = fetch(url, timeout=20)
        d = json.loads(raw.decode("utf-8", "ignore"))
        if isinstance(d, dict) and d.get("title"):
            return d
    except Exception:
        return None
    return None


def thumb_ok(video_id: str) -> str:
    """썸네일 HTTP 200 확인 → 사용할 썸네일 URL(없으면 '')."""
    for name in ("maxresdefault", "hqdefault"):
        u = f"https://i.ytimg.com/vi/{video_id}/{name}.jpg"
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA}, method="HEAD")
            with urllib.request.urlopen(req, timeout=15) as r:
                if r.status == 200:
                    return u
        except Exception:
            continue
    return ""


def acceptable(title: str) -> bool:
    if not title:
        return False
    if BLOCK.search(title):
        return False
    return bool(ALLOW.search(title))


def short_label(title: str) -> str:
    s = re.split(r"\s*[|｜]\s*", title)[0]
    s = re.sub(r"#Shorts", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -·—.,")
    if len(s) > 26:
        s = s[:25].rstrip() + "…"
    return s or title[:26]


def main() -> int:
    existing: dict = {}
    if OUT.exists():
        try:
            existing = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    old_labels = {
        str(it.get("id")): str(it.get("label") or "")
        for it in (existing.get("items") or [])
        if isinstance(it, dict)
    }

    try:
        entries = fetch_atom(CHANNEL_ID)
    except Exception as e:  # noqa: BLE001
        log(f"[warn] 시돈시 피드를 읽지 못했습니다({type(e).__name__}: {e}) → 기존 JSON 유지")
        return 0

    picked: list[dict] = []
    for e in entries:
        if len(picked) >= MAX_ITEMS:
            break
        if not acceptable(e["title"]):
            continue
        oe = oembed(e["id"])
        if not oe:
            continue
        if CHANNEL_NAME not in str(oe.get("author_name") or ""):
            continue
        real_title = str(oe.get("title") or e["title"]).strip()
        if not acceptable(real_title):
            continue
        thumb = thumb_ok(e["id"])
        if not thumb:
            continue
        is_short = "/shorts/" in (e.get("url") or "") or "/shorts/" in real_title.lower()
        when = e["when"].replace(microsecond=0).isoformat()
        picked.append(
            {
                "id": e["id"],
                "title": real_title,
                "label": old_labels.get(e["id"]) or short_label(real_title),
                "type": "쇼츠" if is_short else "본편",
                "publishedAt": when,
                "url": (f"https://www.youtube.com/shorts/{e['id']}" if is_short else f"https://youtu.be/{e['id']}"),
                "thumbnail": thumb,
            }
        )
        time.sleep(0.2)

    if not picked:
        log("[warn] 통과한 시돈시 머플 관련 영상이 0개 → 기존 JSON 유지")
        return 0

    now = dt.datetime.now(KST).replace(microsecond=0)
    payload = dict(existing)
    payload.setdefault("schemaVersion", 1)
    payload["updatedAt"] = now.isoformat()
    payload.setdefault("maxSlides", 4)
    payload.setdefault("maxTalk", MAX_ITEMS)
    payload["items"] = picked
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"SUCCESS: 시돈시 YouTube {len(picked)}편 → {OUT}")
    for it in picked:
        log(f"  - [{it['type']}] {it['label']} ({it['id']}) {it['publishedAt']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

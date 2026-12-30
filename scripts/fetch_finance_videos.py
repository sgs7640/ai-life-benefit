#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""머플 '모으다 > 생활 재테크 추천 영상' 자동 갱신 (2026-12-29, mp886).

매일 06:00 KST 배포 빌드(static.yml)에서 scripts/fetch_benefits.py 가 fetch_news.py 와 함께 호출한다.
- 후보 채널(사용자 선호, 10곳): 제도권주식분석(ETF STUDIO)·머니인사이드·3.1경제독립tv·경제사냥꾼·
  경제명탐정·리스펙 투자플랜·소수몽키·이효석아카데미·박곰희TV·월급쟁이부자들TV
  (박곰희TV·월급쟁이부자들TV는 2026-12-30 추가 — YouTube 공개 채널 페이지/Atom 피드로 채널 ID 확인)
- 각 채널의 공개 최신 영상 목록을 YouTube 공개 Atom 피드(videos.xml)에서 먼저 읽고,
  피드가 막히면(503 등) 채널 '동영상' 페이지의 공개 데이터(ytInitialData)로 대체한다.
- 제목 금지어 필터: 특정 종목 추천·수익 보장·매수/매도 지시·종목/코인/ETF명 등 → 제외
  허용어 필터: 생활 재테크·저축·금리·절세·복지·거시 경제 기초 키워드가 있는 제목만
- oEmbed(HTTP 200)로 실제 공개 영상임을 확인하고, oEmbed 제목 기준으로 필터를 한 번 더 검사한다.
- 채널별 최신 통과 영상 1개씩 → 최신순 상위 3개 → public/data/finance-videos.json
- 통과 영상이 2개 미만이거나 네트워크 오류면 기존 JSON을 덮어쓰지 않고 0으로 종료한다(앱은 기본값 유지).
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
OUT = pathlib.Path(__file__).resolve().parent.parent / "public" / "data" / "finance-videos.json"
MAX_ITEMS = 3
MIN_ITEMS = 2
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# (표시 이름, channel_id) — 사용자가 선호한 채널 풀
CHANNELS = [
    ("머니인사이드", "UCxfko2YOD6DODYRGzeOPhIQ"),
    ("3.1경제독립tv", "UCNlQ2wMsg_mR7brbvOkHrwQ"),
    ("경제사냥꾼", "UC7usMJDHmtbs_oegmzQKKMA"),
    ("경제명탐정", "UC1eyYJRpM_g5WBp60mmRwCQ"),
    ("리스펙 투자플랜", "UC1f_j9wOASvYAvADpwTXT0Q"),
    ("제도권주식분석 by ETF STUDIO", "UCP7SbLrtO4TwE0hLRquXGqA"),
    ("소수몽키", "UCC3yfxS5qC6PCwDzetUuEWg"),
    ("이효석아카데미", "UCxvdCnvGODDyuvnELnLkQWw"),
    # 2026-12-30 추가: 실제 YouTube 채널 페이지·Atom 피드로 확인한 ID
    ("박곰희TV", "UCr7XsrSrvAn_WcU4kF99bbQ"),          # @gomhee
    ("월급쟁이부자들TV", "UCDSj40X9FFUAnx1nv7gQhcA"),   # @weolbu_official
]

# 금지어: 특정 종목 추천·수익 보장·매수/매도 지시·종목/코인/ETF/시황 자극 표현
BLOCK = re.compile(
    r"종목|추천주|급등주|수혜주|주도주|매수|매도|풀매수|손절|익절|목표가|목표주가|상한가|하한가|"
    r"폭등|대박|개이득|수익률|수익 보장|수익|보장|무조건|월배당|배당금|배당|분배금|커버드콜|"
    r"ETF|TIGER|KODEX|ACE |SOL |KIWOOM|레버리지|인버스|비트코인|코인|이더리움|리플|테슬라|"
    r"엔비디아|삼성전자|SK하이닉스|삼전|닉스|하이닉스|애플|마이크로소프트|아마존|팔란티어|"
    r"모더나|자빌|크라우드스트라이크|삼성전기|반도체|스페이스X|증시|코스피|주가|주식|상승장|"
    r"하락장|랠리|급락|급등|폭락|시황|차트|매매|월가|사라|사도|팔까|팔아|팔지|추천|청약|"
    r"비관론|낙관론|성장주|가치주|공모주|멤버십|계좌공개|투자 핵심|투자 포인트|다음\s*주|"
    r"국장|미장|첫 장|주간 전망|시장 전망",
    re.I,
)
# 허용어: 생활 재테크·저축·금리·절세·복지·거시 경제 기초
ALLOW = re.compile(
    r"금리|물가|환율|경제|경기|재정|세금|절세|연금|ISA|IRP|예금|적금|통장|저축|재테크|복지|"
    r"지원금|생계|압류|월세|급여|연말정산|국민연금|건강보험|보험료|소비|지출|월급|소득|주거|"
    r"청년|대출|통신비|수수료|인플레이션|예금자|퇴직|노후|은퇴|빚|소상공인|세제|공제|환급|"
    r"요금|관리비|생활비|가계|고용|실업|임금|기준금리|주택|집값|전세|부동산|의료비|교육비|"
    r"저출산|고령|인구|재난지원|에너지|전기요금|가스비|보험|납부|체납|상속|증여|주민센터|"
    r"정부24|보조금|바우처|환급금|국세청",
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


def parse_relative_age(text: str) -> float | None:
    """'19시간 전' / '1일 전' / '2주 전' / '1개월 전' → 시간(시간 단위)."""
    if not text:
        return None
    m = re.search(r"(\d+)\s*(분|시간|일|주|개월|달|년)\s*전", text)
    if not m:
        if "방금" in text or "초 전" in text:
            return 0.0
        return None
    n = int(m.group(1))
    unit = m.group(2)
    mult = {"분": 1 / 60, "시간": 1, "일": 24, "주": 24 * 7, "개월": 24 * 30, "달": 24 * 30, "년": 24 * 365}[unit]
    return n * mult


def fetch_atom(channel_id: str) -> list[dict]:
    """YouTube 공개 Atom 피드(videos.xml)에서 최신 영상 목록."""
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + urllib.parse.quote(channel_id)
    raw = fetch(url)
    if b"<feed" not in raw[:400]:
        raise ValueError("not atom feed")
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(raw)
    now = dt.datetime.now(dt.timezone.utc)
    out: list[dict] = []
    for e in root.findall("a:entry", ns):
        vid = (e.findtext("yt:videoId", default="", namespaces=ns) or "").strip()
        title = (e.findtext("a:title", default="", namespaces=ns) or "").strip()
        pub = (e.findtext("a:published", default="", namespaces=ns) or "").strip()
        age = None
        if pub:
            try:
                t = dt.datetime.fromisoformat(pub.replace("Z", "+00:00"))
                age = max(0.0, (now - t).total_seconds() / 3600.0)
            except Exception:
                age = None
        if vid and title:
            out.append({"id": vid, "title": title, "age": age})
    if not out:
        raise ValueError("empty atom feed")
    return out


def _walk_lockups(node, out: list[dict]) -> None:
    if isinstance(node, dict):
        if "lockupViewModel" in node and isinstance(node["lockupViewModel"], dict):
            lv = node["lockupViewModel"]
            cid = lv.get("contentId")
            md = (lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}
            title = ((md.get("title") or {}).get("content")) or ""
            rows = ((md.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or []
            parts: list[str] = []
            for r in rows:
                for p in (r.get("metadataParts") or []):
                    t = ((p.get("text") or {}).get("content"))
                    if t:
                        parts.append(str(t))
                for p in (r.get("metadataParts") or []):
                    if p.get("accessibilityLabel"):
                        parts.append(str(p["accessibilityLabel"]))
            age = None
            for t in reversed(parts):
                age = parse_relative_age(t)
                if age is not None:
                    break
            if cid and title:
                out.append({"id": str(cid), "title": str(title), "age": age})
        elif "videoRenderer" in node and isinstance(node["videoRenderer"], dict):
            v = node["videoRenderer"]
            cid = v.get("videoId")
            title = ""
            try:
                title = v["title"]["runs"][0]["text"]
            except Exception:
                title = (v.get("title") or {}).get("simpleText", "") or ""
            pub = ((v.get("publishedTimeText") or {}).get("simpleText")) or ""
            if cid and title:
                out.append({"id": str(cid), "title": str(title), "age": parse_relative_age(pub)})
        for x in node.values():
            _walk_lockups(x, out)
    elif isinstance(node, list):
        for x in node:
            _walk_lockups(x, out)


def fetch_channel_page(channel_id: str) -> list[dict]:
    """채널 '동영상' 페이지 HTML의 공개 초기 데이터에서 최신 영상 목록."""
    url = "https://www.youtube.com/channel/" + urllib.parse.quote(channel_id) + "/videos"
    html = fetch(url, timeout=30, accept_lang=True).decode("utf-8", "ignore")
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html, re.S)
    if not m:
        raise ValueError("ytInitialData not found")
    data = json.loads(m.group(1))
    out: list[dict] = []
    _walk_lockups(data, out)
    if not out:
        raise ValueError("no videos parsed")
    return out


def oembed(video_id: str) -> dict | None:
    url = "https://www.youtube.com/oembed?url=" + urllib.parse.quote(
        "https://www.youtube.com/watch?v=" + video_id, safe=""
    ) + "&format=json"
    try:
        raw = fetch(url, timeout=20)
        d = json.loads(raw.decode("utf-8", "ignore"))
        if isinstance(d, dict) and d.get("title"):
            return d
    except Exception:
        return None
    return None


def acceptable(title: str) -> bool:
    if not title:
        return False
    if BLOCK.search(title):
        return False
    return bool(ALLOW.search(title))


def main() -> int:
    existing: dict = {}
    if OUT.exists():
        try:
            existing = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    picked: list[dict] = []
    errors: list[str] = []

    for name, cid in CHANNELS:
        vids: list[dict] = []
        try:
            vids = fetch_atom(cid)
        except Exception as e:
            errors.append(f"{name}: atom {type(e).__name__} {e}")
            try:
                vids = fetch_channel_page(cid)
            except Exception as e2:
                errors.append(f"{name}: page {type(e2).__name__} {e2}")
                continue
        # 최신순 → 금지어/허용어 필터 → oEmbed 200 확인
        vids_sorted = sorted(vids, key=lambda v: (v.get("age") is None, v.get("age") if v.get("age") is not None else 9e9))
        for v in vids_sorted[:15]:
            if not acceptable(v["title"]):
                continue
            oe = oembed(v["id"])
            if not oe:
                continue
            real_title = str(oe.get("title") or v["title"]).strip()
            if not acceptable(real_title):
                continue
            author = str(oe.get("author_name") or name).strip()
            picked.append(
                {
                    "id": v["id"],
                    "ch": author or name,
                    "title": real_title,
                    "age": v.get("age"),
                    "published": None,
                    "url": "https://www.youtube.com/watch?v=" + v["id"],
                }
            )
            break  # 채널별 최신 통과 영상 1개
        time.sleep(0.25)

    picked.sort(key=lambda x: (x.get("age") is None, x.get("age") if x.get("age") is not None else 9e9))
    items = picked[:MAX_ITEMS]
    if len(items) < MIN_ITEMS:
        log(f"[warn] 통과 영상 {len(items)}개(<{MIN_ITEMS}) → 기존 finance-videos.json 유지")
        for e in errors:
            log("  - " + e)
        return 0

    now = dt.datetime.now(KST).replace(microsecond=0)
    for it in items:
        it.pop("age", None)
        it["published"] = now.isoformat()
    payload = {
        "schemaVersion": 1,
        "updatedAt": now.isoformat(),
        "source": "YouTube 공개 피드 자동 갱신 (videos.xml/채널 페이지 · oEmbed 200 확인)",
        "rule": "생활 재테크·저축·금리·절세·복지·거시 기초만 · 종목 추천/수익 보장/매수·매도 제외",
        "channels": [{"name": n, "id": c} for n, c in CHANNELS],
        "count": len(items),
        "items": items,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"SUCCESS: {len(items)} videos → {OUT}")
    for it in items:
        log(f"  - [{it['ch']}] {it['title'][:70]} ({it['id']})")
    if errors:
        log(f"warn: {len(errors)} channel errors")
        for e in errors[:8]:
            log("  - " + e)
    return 0


if __name__ == "__main__":
    sys.exit(main())

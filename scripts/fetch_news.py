#!/usr/bin/env python3
"""머플뉴스 최신 뉴스 RSS 수집 → public/news.json 갱신.

- public/news.json 의 기존 `articles`(M+ 핵심 가이드 카드)와 `schemaVersion` 은 그대로 보존하고,
  `updatedAt`(KST ISO), `sources`, `items` 만 새로 쓴다.
- 실제 한국어 RSS(연합뉴스·경향신문 공식 피드 + Google 뉴스 한국어 검색 피드)를 HTTP로 받아
  카테고리별로 정리한다. 가짜/하드코딩 기사는 넣지 않는다.
- 외부 라이브러리 없이 표준 라이브러리만 사용(GitHub Actions python 3.11/3.12).
- 수집 결과가 기준(최소 건수·카테고리 수)에 못 미치면 파일을 덮어쓰지 않고 종료 코드 1.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
NEWS_FILE = ROOT / "public" / "news.json"

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(dt.timezone.utc)
MAX_AGE_DAYS = 14
PER_CATEGORY = 6          # 카테고리별 최대 건수 (7개 × 6 = 최대 42건)
MAX_PER_PUBLISHER = 2     # 같은 언론사가 한 카테고리를 독점하지 않도록
MIN_ITEMS = 18
MIN_CATEGORIES = 5
DEADLINE_WINDOW_DAYS = 30
MAX_DEADLINES = 5

# tistory benefits.json 위치: CI 빌드 산출물(public/data/benefits.json) 또는 환경변수 BENEFITS_JSON
BENEFITS_JSON = os.environ.get("BENEFITS_JSON") or str(ROOT / "public" / "data" / "benefits.json")

CATEGORIES = ["맞춤복지", "생활비 절약", "금융·저축", "투자정보", "생활 꿀팁", "미래자산", "세계·지정학"]

UA = "Mozilla/5.0 (compatible; MoneyPlusNewsBot/1.0; +https://sgs7640.github.io/ai-life-benefit/)"

# 카테고리별 제목 판별 키워드 (제목에 하나 이상 있어야 채택)
KEYWORDS = {
    "맞춤복지": [
        "지원금", "정부지원", "보조금", "바우처", "복지", "기초생활", "수급자", "장애인", "장애",
        "노인", "어르신", "아동수당", "부모급여", "출산", "난임", "돌봄", "의료비", "월세",
        "생계급여", "긴급복지", "양육수당", "한부모", "차상위", "주거지원", "가족수당",
        "국민기초", "복지로", "정부24", "에너지바우처", "지원사업", "지원 확대", "지원한다",
        "무상", "장학금", "취약계층", "지원 대상",
    ],
    "생활비 절약": [
        "절약", "절감", "할인", "캐시백", "환급", "알뜰", "알뜰폰", "통신비", "전기요금",
        "가스비", "난방비", "냉방비", "연료비", "상품권", "지역화폐", "포인트", "가성비",
        "짠테크", "공과금", "주유", "유류비", "반값", "특가", "세일", "무료로", "요금제",
        "통신요금", "보험료 절감",
    ],
    "금융·저축": [
        "예금", "적금", "금리", "이자", "저축", "ISA", "IRP", "연금저축", "연말정산",
        "세액공제", "절세", "대출", "환전", "청약", "목돈", "재형저축", "중도상환", "원리금",
        "정기예금", "정기적금", "파킹통장",
    ],
    "투자정보": [
        "코스피", "코스닥", "증시", "주가", "주식", "ETF", "펀드", "채권", "투자", "나스닥",
        "S&P", "환율", "비트코인", "코인", "급등", "급락", "개미", "증권", "배당", "리츠",
        "배당주", "공모주",
    ],
    "생활 꿀팁": [
        "꿀팁", "알아두면", "꿀조합", "정리법", "관리법", "사용법", "보관법", "청소", "결로",
        "곰팡이", "보일러", "제습", "전기세", "절약법", "빨래", "해동", "살림", "장보기",
        "요리", "음식", "생활 정보", "생활정보", "겨울철",
    ],
    "미래자산": [
        "노후", "연금", "퇴직연금", "자산관리", "재테크", "은퇴", "상속", "증여", "노후자금",
        "부자", "자산가", "연금저축", "평생직장", "파이어족",
    ],
    "세계·지정학": [
        "세계경제", "세계 경제", "글로벌경제", "글로벌 경제", "국제경제", "국제 경제",
        "지정학", "국제정세", "국제 정세", "세계정세", "미중", "미·중",
        "국제유가", "국제 유가", "유가", "원유", "천연가스",
        "환율", "달러강세", "달러 약세", "엔/달러", "원/달러", "엔화",
        "연준", "금리", "국채", "물가", "인플레이션", "경제성장률", "성장률",
        "관세", "무역", "수출통제", "수출 통제", "칩통제", "공급망", "제재", "무역전쟁", "휴전",
        "트럼프", "백악관", "대만", "중국", "러시아", "우크라", "이스라엘", "이란", "중동",
        "쿠바", "사우디", "유럽", "유럽연합", "NATO", "나토", "일본은행",
        "공습", "군사", "전쟁", "외교", "정상회담", "정상회의", "경제단절", "세계 국채",
        "아시아 주가", "미증시", "美증시", "월가",
    ],
}

# 세계·지정학 전용: 광고·낚시·투자 권유(종목 추천·매수/매도 지시) 제목 제외
WORLD_BLOCK = re.compile(
    r"(종목\s*추천|매수\s*(추천|의견|타이밍|권유)|매도\s*(추천|타이밍|권유)|리딩방|급등주|"
    r"대박\s*종목|목표주가|유료\s*방송|주식\s*추천|비대면\s*계좌\s*개설|수익률\s*보장|"
    r"무료\s*체험|상품권\s*증정|이벤트|협찬|브런치|검역|방역|감염|확진|예방접종|백신|"
    r"의장|회장|총회|협의회|동포|선임|임명|시상|축제|박람회|콘서트|팬미팅|공연|전시회)"
)
WORLD_PUBLISHER_BLOCK = {"브런치", "네이버 프리미엄콘텐츠", "네이버 프리미엄 콘텐츠"}

# 카테고리와 무관하게 버리는 제목/언론사 패턴
TITLE_BLOCK = re.compile(
    r"(부고|인사\s*\[|인사말|\[포토\]|\[사진\]|화보|오늘의 운세|운세|로또|채용|"
    r"인사이동|동정|신간|베스트셀러|드라마|예능|아이돌|배우|가수|결혼|열애|이혼|"
    r"스포츠|야구|축구|농구|배구|골프|올림픽|월드컵|프로야구|KBO|MLB|EPL|"
    r"해킹|유출|화재|숨진|숨져|숨졌|사망|부상|검거|구속|기소|재판|선고|집행유예|사기|횡령|"
    r"논란|갈등|파업|시위|집회|폭행|음주|마약|살인|유괴|실종|체포|송치)"
)
PUBLISHER_BLOCK = {"dosya haber", "블로그차트", "갤러리"}

GOOGLE_NEWS = "https://news.google.com/rss/search?{query}"

# 카테고리별 Google 뉴스 한국어 검색 (when: 기간 제한으로 최신 기사만)
GOOGLE_QUERIES = {
    "맞춤복지": [
        "정부지원금 복지 혜택 when:7d",
        "기초생활수급 지원금 신청 when:7d",
        "정부24 복지 서비스 신청 when:14d",
    ],
    "생활비 절약": [
        "생활비 절약 when:14d",
        "전기요금 난방비 절약 when:7d",
        "알뜰폰 통신비 절약 when:14d",
        "지역화폐 상품권 할인 when:14d",
    ],
    "금융·저축": [
        "예금 적금 금리 when:7d",
        "연말정산 ISA IRP 절세 when:14d",
        "은행 대출 금리 when:7d",
    ],
    "투자정보": [
        "코스피 증시 ETF when:2d",
        "주식 투자 전망 when:2d",
        "원달러 환율 비트코인 when:2d",
    ],
    "생활 꿀팁": [
        "생활 꿀팁 when:14d",
        "생활정보 알아두면 when:14d",
        "겨울 보일러 난방 관리 방법 when:14d",
    ],
    "미래자산": [
        "노후 연금 자산관리 when:14d",
        "퇴직연금 재테크 when:14d",
    ],
    "세계·지정학": [
        "국제유가 환율 금리 when:7d",
        "미국 연준 금리 인상 인하 when:7d",
        "트럼프 관세 무역 when:7d",
        "세계 경제 전망 when:7d",
        "국제 정세 when:7d",
    ],
}

# 공식 언론사 RSS (직접 링크 + 요약 제공). 카테고리는 제목 키워드로 분류한다.
DIRECT_FEEDS = [
    ("연합뉴스", "사회", "https://www.yna.co.kr/rss/society.xml"),
    ("연합뉴스", "경제", "https://www.yna.co.kr/rss/economy.xml"),
    ("연합뉴스", "산업", "https://www.yna.co.kr/rss/industry.xml"),
    ("연합뉴스", "건강", "https://www.yna.co.kr/rss/health.xml"),
    ("연합뉴스", "정치", "https://www.yna.co.kr/rss/politics.xml"),
    ("연합뉴스", "국제", "https://www.yna.co.kr/rss/international.xml"),
    ("경향신문", "경제", "https://www.khan.co.kr/rss/rssdata/economy_news.xml"),
    ("경향신문", "사회", "https://www.khan.co.kr/rss/rssdata/society_news.xml"),
]


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def fetch(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def clean_text(value: str | None) -> str:
    """HTML 태그·엔티티·특수 공백 제거."""
    if not value:
        return ""
    s = re.sub(r"<[^>]+>", " ", value)
    s = html.unescape(s)
    s = s.replace("\u3000", " ").replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def clean_publisher(value: str | None) -> str:
    s = clean_text(value)
    s = re.sub(r"^(::|\[|\|)\s*|\s*(::|\]|\|)$", "", s).strip()
    return s


def parse_date(text: str | None) -> dt.datetime | None:
    if not text:
        return None
    text = text.strip()
    try:
        d = email.utils.parsedate_to_datetime(text)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except Exception:
        pass
    try:
        d = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d
    except Exception:
        return None


def strip_google_suffix(title: str, publisher: str) -> str:
    t = title.strip()
    if publisher and t.endswith(" - " + publisher):
        t = t[: -(len(publisher) + 3)].strip()
    elif publisher and t.endswith(" - " + publisher.replace(" ", "")):
        t = t[: -(len(publisher.replace(" ", "")) + 3)].strip()
    return t


def norm_title(title: str) -> str:
    s = unicodedata.normalize("NFKC", title).lower()
    return re.sub(r"[^0-9a-z가-힣]", "", s)


def bigrams(s: str) -> set[str]:
    return {s[i : i + 2] for i in range(max(0, len(s) - 1))}


def similar(a: str, b: str, threshold: float = 0.42) -> bool:
    if not a or not b:
        return False
    if a == b or (min(len(a), len(b)) >= 12 and (a in b or b in a)):
        return True
    ga, gb = bigrams(a), bigrams(b)
    if not ga or not gb:
        return False
    inter = len(ga & gb)
    return inter / min(len(ga), len(gb)) >= threshold


def valid_publisher(name: str) -> bool:
    if not name or len(name) > 20:
        return False
    low = name.lower()
    if low in PUBLISHER_BLOCK:
        return False
    if "://" in name or "www." in low or re.search(r"\.(com|kr|net|org|co\.kr|[a-z]{2})$", low):
        return False
    if not re.search(r"[가-힣A-Za-z]", name):
        return False
    return True


# 부분 문자열 오탐 방지: '청소'가 '청소년·청소차'에 걸리지 않도록 경계를 확인한다.
KEYWORD_GUARD = {
    "청소": re.compile(r"청소(?!년|차)"),
}


def title_matches(title: str, category: str) -> bool:
    t = title.lower()
    for k in KEYWORDS[category]:
        guard = KEYWORD_GUARD.get(k)
        if guard is not None:
            if guard.search(t):
                return True
        elif k.lower() in t:
            return True
    return False


def classify(title: str) -> str | None:
    """직접 RSS 기사 제목을 카테고리로 분류 (키워드 점수 최고)."""
    for c in ["맞춤복지", "생활비 절약", "금융·저축", "투자정보", "미래자산", "생활 꿀팁", "세계·지정학"]:
        if title_matches(title, c):
            return c
    return None


def parse_rss(raw: bytes) -> list[ET.Element]:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        root = ET.fromstring(raw.decode("utf-8", "ignore").lstrip("\ufeff").encode("utf-8"))
    ch = root.find("channel")
    if ch is None:
        return []
    return ch.findall("item")


def make_item(category: str, title: str, publisher: str, published: dt.datetime, link: str, summary: str) -> dict:
    key = norm_title(title)[:60] + "|" + published.astimezone(KST).date().isoformat()
    return {
        "id": hashlib.sha1(key.encode("utf-8")).hexdigest()[:12],
        "category": category,
        "title": title[:140],
        "publisher": publisher,
        "publishedAt": published.astimezone(KST).replace(microsecond=0).isoformat(),
        "link": link,
        "summary": summary[:200],
    }


def collect_google(category: str, items: list[dict], feed_errors: list[str]) -> int:
    added = 0
    for query in GOOGLE_QUERIES[category]:
        url = GOOGLE_NEWS.format(query=urllib.parse.urlencode({"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"}))
        try:
            elems = parse_rss(fetch(url))
        except Exception as e:  # 피드 하나가 실패해도 나머지는 계속
            feed_errors.append(f"google:{query}: {e}")
            log(f"[warn] google '{query}': {e}")
            continue
        for el in elems:
            title_raw = clean_text(el.findtext("title"))
            link = (el.findtext("link") or "").strip()
            pub = parse_date(el.findtext("pubDate"))
            publisher = clean_publisher(el.findtext("source"))
            if not title_raw or not link.startswith(("http://", "https://")) or not pub:
                continue
            title = strip_google_suffix(title_raw, publisher)
            if not title or len(title) < 8:
                continue
            age = NOW - pub.astimezone(dt.timezone.utc)
            if age.total_seconds() < -3600 or age.days > MAX_AGE_DAYS:
                continue
            if TITLE_BLOCK.search(title) or not valid_publisher(publisher):
                continue
            if category == "세계·지정학" and (WORLD_BLOCK.search(title) or publisher in WORLD_PUBLISHER_BLOCK):
                continue
            if not title_matches(title, category):
                continue
            items.append(make_item(category, title, publisher, pub, link, ""))
            added += 1
        time.sleep(0.9)  # Google 뉴스 검색 피드 429 예방(2026-12-28 세계·지정학 쿼리 추가 후 여유를 둠)
    return added


def collect_direct(items: list[dict], feed_errors: list[str], used_sources: set[str]) -> int:
    added = 0
    for name, section, url in DIRECT_FEEDS:
        try:
            elems = parse_rss(fetch(url))
        except Exception as e:
            feed_errors.append(f"{name} {section}: {e}")
            log(f"[warn] {name} {section}: {e}")
            continue
        got = 0
        for el in elems:
            title = clean_text(el.findtext("title"))
            link = (el.findtext("link") or "").strip()
            pub = parse_date(el.findtext("pubDate") or el.findtext("{*}date"))
            if not title or not link.startswith(("http://", "https://")) or not pub:
                continue
            age = NOW - pub.astimezone(dt.timezone.utc)
            if age.total_seconds() < -3600 or age.days > MAX_AGE_DAYS:
                continue
            if TITLE_BLOCK.search(title) or len(title) < 8:
                continue
            category = classify(title)
            if not category:
                continue
            if category == "세계·지정학" and (WORLD_BLOCK.search(title) or name in WORLD_PUBLISHER_BLOCK):
                continue
            summary = clean_text(el.findtext("description"))
            summary = re.sub(r"^(\([^)]{1,30}\)\s*)?[가-힣]{2,4}\s*(기자|특파원)\s*=\s*", "", summary)
            if len(summary) < 15:
                summary = ""
            items.append(make_item(category, title, name, pub, link, summary))
            got += 1
            added += 1
        if got:
            used_sources.add(f"{name} {section}")
    return added


def select(items: list[dict], order_preference: list[str]) -> tuple[list[dict], list[str]]:
    """카테고리별 최신순 + 언론사 중복 제한 + 유사 제목 제거."""
    by_cat: dict[str, list[dict]] = {c: [] for c in CATEGORIES}
    for it in items:
        by_cat[it["category"]].append(it)

    picked: list[dict] = []
    for c in CATEGORIES:
        pool = sorted(by_cat[c], key=lambda x: x["publishedAt"], reverse=True)
        # 직접 언론사 피드(연합·경향)를 우선 검토하되 최신순 유지
        pool.sort(key=lambda x: (0 if x["publisher"] in ("연합뉴스", "경향신문") else 1, _neg_ts(x["publishedAt"])))
        chosen: list[dict] = []
        seen_norm: list[str] = []
        per_pub: dict[str, int] = {}
        seen_links: set[str] = set()
        for it in pool:
            if len(chosen) >= PER_CATEGORY:
                break
            if it["link"] in seen_links:
                continue
            nt = norm_title(it["title"])
            if any(similar(nt, s) for s in seen_norm):
                continue
            if per_pub.get(it["publisher"], 0) >= MAX_PER_PUBLISHER:
                continue
            chosen.append(it)
            seen_norm.append(nt)
            seen_links.add(it["link"])
            per_pub[it["publisher"]] = per_pub.get(it["publisher"], 0) + 1
        # 최신순 정렬
        chosen.sort(key=lambda x: x["publishedAt"], reverse=True)
        picked.extend(chosen)
        log(f"[{c}] {len(chosen)}건 (후보 {len(pool)}건)")

    picked.sort(key=lambda x: x["publishedAt"], reverse=True)
    # 전역 중복 링크/유사 제목 제거 (카테고리 간 중복)
    final: list[dict] = []
    seen_links: set[str] = set()
    seen_norms: list[str] = []
    for it in picked:
        nt = norm_title(it["title"])
        if it["link"] in seen_links or any(similar(nt, s, 0.5) for s in seen_norms):
            continue
        final.append(it)
        seen_links.add(it["link"])
        seen_norms.append(nt)
    return final, sorted({it["category"] for it in final}, key=CATEGORIES.index)


def _neg_ts(iso: str) -> float:
    return -dt.datetime.fromisoformat(iso).timestamp()


DATE_PAT = re.compile(r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?")
NARROW_WORDS = ("농가", "농기계", "어선", "어업", "과수", "화훼", "포장재", "시범", "임산부", "백일해",
                "예방접종", "국가대표", "선수촌", "견학", "국유재산", "사용료 경감")


def extract_benefit_deadlines(today: dt.date) -> list[dict]:
    """정부24 공공서비스 데이터(신청기한)에서 오늘~30일 안에 마감하는 항목을 뽑는다."""
    path = pathlib.Path(BENEFITS_JSON)
    if not path.exists():
        log(f"[info] benefits.json 없음({path}) — 공공서비스 마감 일정은 생략")
        return []
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        rows = d.get("data") or []
    except Exception as e:
        log(f"[warn] benefits.json 읽기 실패: {e}")
        return []
    out = []
    for r in rows:
        name = clean_text(str(r.get("서비스명") or ""))
        period = clean_text(str(r.get("신청기한") or ""))
        if not name or not period or any(x in name for x in ("테스트", "시연")):
            continue
        ds = []
        for y, mo, dd in DATE_PAT.findall(period):
            try:
                ds.append(dt.date(int(y), int(mo), int(dd)))
            except ValueError:
                pass
        if not ds:
            continue
        end = max(ds)
        if not (today <= end <= today + dt.timedelta(days=DEADLINE_WINDOW_DAYS)):
            continue
        if len(ds) >= 2 and min(ds) > today:
            continue
        org = clean_text(str(r.get("소관기관명") or ""))
        url = str(r.get("상세조회URL") or "").strip()
        if not (re.search(r"svcSeq=\d+", url) and url.startswith("https://")):
            url = ""
        org_type = str(r.get("소관기관유형") or "")
        narrow = any(k in name for k in NARROW_WORDS)
        core = org_type in ("중앙행정기관", "공공기관")
        out.append({
            "label": name[:44], "org": org[:24], "deadline": end.isoformat(),
            "period": period[:80], "link": url, "kind": "benefit",
            "_rank": (0 if core and not narrow else (1 if not narrow else 2)),
        })
    out.sort(key=lambda x: (x["deadline"], x["_rank"], x["label"]))
    picked, seen = [], set()
    for x in out:
        if x["label"] in seen:
            continue
        seen.add(x["label"])
        picked.append(x)
        if len(picked) >= 4:
            break
    return picked


def general_deadlines(today: dt.date) -> list[dict]:
    """제도상 날짜가 정해진 공적 납입·납부 마감 (출처를 함께 표기)."""
    year = today.year
    items = [
        {"label": "연금저축·IRP 세액공제 납입 마감", "org": "소득세법 · 매년 12월 31일까지",
         "deadline": f"{year}-12-31", "period": f"{year}.1.1.~{year}.12.31.", "link": "", "kind": "general"},
    ]
    out = []
    for it in items:
        d = dt.date.fromisoformat(it["deadline"])
        if today <= d <= today + dt.timedelta(days=DEADLINE_WINDOW_DAYS):
            out.append(it)
        elif today > d:  # 연말이 지났으면 다음 해 날짜로
            nd = dt.date(year + 1, 12, 31)
            if today <= nd <= today + dt.timedelta(days=DEADLINE_WINDOW_DAYS):
                it = dict(it, deadline=nd.isoformat())
                out.append(it)
    return out


def build_deadlines(today: dt.date) -> list[dict]:
    rows = extract_benefit_deadlines(today) + general_deadlines(today)
    rows.sort(key=lambda x: (x["deadline"], 0 if x.get("kind") == "general" else 1))
    clean_rows = []
    seen = set()
    for x in rows:
        key = (x["label"], x["deadline"])
        if key in seen:
            continue
        seen.add(key)
        clean_rows.append({k: x[k] for k in ("label", "org", "deadline", "period", "link", "kind")})
    return clean_rows[:MAX_DEADLINES]


def main() -> int:
    # 기존 파일 보존
    existing: dict = {}
    if NEWS_FILE.exists():
        try:
            existing = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            log(f"[warn] 기존 news.json 읽기 실패: {e}")
            existing = {}
    articles = existing.get("articles")
    if not isinstance(articles, list):
        log("[error] 기존 news.json에 articles 배열이 없어 덮어쓰지 않습니다.")
        return 1

    raw_items: list[dict] = []
    feed_errors: list[str] = []
    used_sources: set[str] = set()
    for c in CATEGORIES:
        collect_google(c, raw_items, feed_errors)
    collect_direct(raw_items, feed_errors, used_sources)

    final, cats = select(raw_items, CATEGORIES)
    if len(final) < MIN_ITEMS or len(cats) < MIN_CATEGORIES:
        log(f"[error] 수집 부족: {len(final)}건 / {len(cats)}개 카테고리 (원시 {len(raw_items)}건). 기존 news.json 유지.")
        for e in feed_errors:
            log("  - " + e)
        return 1

    sources = ["연합뉴스 RSS", "경향신문 RSS"]
    if any(it["link"].startswith("https://news.google.com/") for it in final):
        sources.append("Google 뉴스 검색")
    publishers = sorted({it["publisher"] for it in final})
    now_kst = dt.datetime.now(KST).replace(microsecond=0)

    payload = dict(existing)
    payload["schemaVersion"] = existing.get("schemaVersion", 1)
    payload["articles"] = articles
    payload["updatedAt"] = now_kst.isoformat()
    payload["sources"] = sources
    payload["publishers"] = publishers
    payload["items"] = final
    today_kst = now_kst.date()
    new_deadlines = build_deadlines(today_kst)
    old_deadlines = existing.get("deadlines") if isinstance(existing.get("deadlines"), list) else []
    if not pathlib.Path(BENEFITS_JSON).exists() and old_deadlines:
        # 로컬 실행처럼 정부24 데이터(benefits.json)가 없을 때는 기존 마감 일정을 보존한다(CI 빌드에서는 재계산).
        kept = [x for x in old_deadlines if isinstance(x, dict) and isinstance(x.get("deadline"), str) and x["deadline"] >= today_kst.isoformat()]
        if kept:
            new_deadlines = kept
            log(f"[info] benefits.json 없음 → 기존 deadlines {len(kept)}건 유지")
    payload["deadlines"] = new_deadlines
    log(f"deadlines: {len(payload['deadlines'])}건")

    NEWS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"SUCCESS: {len(final)} items / {len(cats)} categories / {len(publishers)} publishers → {NEWS_FILE}")
    if feed_errors:
        log(f"warn: {len(feed_errors)} feed errors (나머지로 구성)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

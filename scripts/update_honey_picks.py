#!/usr/bin/env python3
"""머니플러스 꿀통(🍯) 배지 데이터 갱신.

public/honey-picks.json 의 manual(운영자가 직접 고정한 꿀통)을 최우선으로 보존하고,
빈자리(최대 3개 - manual)만 auto 로 보충한다.
- manual 은 expiresAt >= today 인 항목만 보존한다.
- auto 는 1) 최근 갱신된 저장소 데이터 파일, 2) 월별 시즌 규칙 순으로 채운다.
- 결과가 기존과 같으면 파일을 다시 쓰지 않는다.
"""
import argparse
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
DATA_FILE = PUBLIC / "honey-picks.json"
NEWS_FILE = PUBLIC / "news.json"
BENEFITS_FILE = PUBLIC / "data" / "benefits.json"

KST = datetime.timezone(datetime.timedelta(hours=9))
MAX_COUNT = 3
FRESH_DAYS = 7

# public/index.html '모으다' 홈 카드 제목과 정확히 일치해야 하는 id
CARD_IDS = {
    "지역화폐 주유소",
    "통신비 절약",
    "맞춤복지",
    "정부지원금",
    "여행·생활정보",
    "생활물가정보",
    "금융·절세",
    "숨은 돈 찾기",
}

# 월별 시즌 규칙: (시작월, 끝월), [(카드 id, reason), ...] 우선순위 순
SEASONS = [
    ((12, 1), [
        ("금융·절세", "연말정산·ISA·IRP 절세 계좌 점검"),
        ("통신비 절약", "연말 약정 만료·요금제 재점검"),
        ("여행·생활정보", "겨울 여행·숙박 취소 조건 확인"),
        ("지역화폐 주유소", "연말 지역화폐 잔액·가맹 주유소 확인"),
        ("정부지원금", "겨울철 난방비·에너지 지원 확인"),
        ("맞춤복지", "연말 복지급여 신청 기한 확인"),
    ]),
    ((2, 3), [
        ("맞춤복지", "봄맞이 복지·주거 지원 신청 확인"),
        ("정부지원금", "새 학기·봄철 지원금 신청 기간 확인"),
        ("금융·절세", "연말정산 이후 절세 계좌 점검"),
        ("통신비 절약", "약정·요금제 재점검"),
        ("생활물가정보", "봄철 장보기 물가 비교"),
        ("지역화폐 주유소", "지역화폐 가맹 주유소 확인"),
    ]),
    ((4, 6), [
        ("여행·생활정보", "봄·초여름 여행 경비 비교"),
        ("생활물가정보", "장보기·생활물가 시세 확인"),
        ("정부지원금", "상반기 지원금·보조금 신청 확인"),
        ("지역화폐 주유소", "지역화폐 가맹 주유소 확인"),
        ("통신비 절약", "요금제·알뜰폰 비교"),
        ("금융·절세", "예·적금 금리 비교"),
    ]),
    ((7, 8), [
        ("여행·생활정보", "휴가철 여행·숙박 취소 조건 확인"),
        ("통신비 절약", "휴가철 로밍·요금제 확인"),
        ("생활물가정보", "여름철 장보기 물가 비교"),
        ("지역화폐 주유소", "지역화폐 가맹 주유소 확인"),
        ("정부지원금", "여름철 냉방비·에너지 지원 확인"),
        ("맞춤복지", "하반기 복지급여 신청 확인"),
    ]),
    ((9, 11), [
        ("맞춤복지", "가을철 복지·주거 지원 확인"),
        ("정부지원금", "하반기 지원금·보조금 신청 확인"),
        ("금융·절세", "예·적금 금리·절세 계좌 점검"),
        ("생활물가정보", "가을 장보기 물가 비교"),
        ("지역화폐 주유소", "지역화폐 가맹 주유소 확인"),
        ("통신비 절약", "요금제·알뜰폰 비교"),
    ]),
]

# news.json 분야 -> 모으다 홈 카드 id
NEWS_CATEGORY_TO_ID = {
    "맞춤복지": "맞춤복지",
    "미래자산": "금융·절세",
    "투자정보": "금융·절세",
}


def kst_today():
    return datetime.datetime.now(KST).date()


def month_end(year, month):
    if month == 12:
        return datetime.date(year, 12, 31)
    return datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)


def season_for(today):
    """오늘 날짜가 속한 시즌의 (규칙 목록, 시즌 시작일, 시즌 종료일)을 돌려준다."""
    for (start_m, end_m), rules in SEASONS:
        if start_m > end_m:  # 12월~1월처럼 해를 넘기는 시즌
            if today.month == start_m:
                start = datetime.date(today.year, start_m, 1)
                end = month_end(today.year + 1, end_m)
                return rules, start, end
            if today.month == end_m:
                start = datetime.date(today.year - 1, start_m, 1)
                end = month_end(today.year, end_m)
                return rules, start, end
        elif start_m <= today.month <= end_m:
            start = datetime.date(today.year, start_m, 1)
            end = month_end(today.year, end_m)
            return rules, start, end
    return [], today, today


def fresh_data_candidates(today):
    """최근 갱신된 저장소 데이터 파일에서 auto 후보를 찾는다 (우선 1)."""
    out = []

    # 1) 정부24 공공서비스 데이터 (Deploy 빌드가 runner 안에서 생성)
    if BENEFITS_FILE.exists():
        try:
            d = json.loads(BENEFITS_FILE.read_text(encoding="utf-8"))
            ts = str(d.get("updated_at", ""))
            day = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(KST).date()
            age = (today - day).days
            total = d.get("totalCount") or len(d.get("data") or [])
            if 0 <= age <= FRESH_DAYS and total:
                out.append({
                    "id": "정부지원금",
                    "reason": f"정부24 공공서비스 {int(total):,}건 최신 갱신",
                    "updatedAt": day.isoformat(),
                    "expiresAt": (day + datetime.timedelta(days=FRESH_DAYS)).isoformat(),
                })
        except Exception as e:  # 데이터 파일이 깨져도 갱신은 계속한다
            print(f"[skip] benefits.json: {e}", file=sys.stderr)

    # 2) 머플 뉴스: 최근 게시된 글의 분야 카드
    if NEWS_FILE.exists():
        try:
            d = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
            arts = [
                a for a in d.get("articles", [])
                if a.get("status") == "published" and a.get("date") and NEWS_CATEGORY_TO_ID.get(a.get("category"))
            ]
            arts.sort(key=lambda a: str(a.get("date")), reverse=True)
            for a in arts:
                day = datetime.date.fromisoformat(str(a["date"]))
                age = (today - day).days
                if 0 <= age <= FRESH_DAYS:
                    card_id = NEWS_CATEGORY_TO_ID[a["category"]]
                    if any(x["id"] == card_id for x in out):
                        continue
                    out.append({
                        "id": card_id,
                        "reason": str(a.get("title") or "")[:60],
                        "updatedAt": day.isoformat(),
                        "expiresAt": (day + datetime.timedelta(days=FRESH_DAYS)).isoformat(),
                    })
        except Exception as e:
            print(f"[skip] news.json: {e}", file=sys.stderr)

    return out


def seasonal_candidates(today):
    """월별 시즌 규칙으로 auto 후보를 만든다 (우선 2)."""
    rules, start, end = season_for(today)
    return [
        {
            "id": card_id,
            "reason": reason,
            "updatedAt": start.isoformat(),
            "expiresAt": end.isoformat(),
        }
        for card_id, reason in rules
    ]


def valid_manual(item, today):
    if not isinstance(item, dict):
        return False
    if item.get("id") not in CARD_IDS:
        return False
    if not str(item.get("reason") or "").strip():
        return False
    expires = str(item.get("expiresAt") or "").strip()
    if expires:
        try:
            if datetime.date.fromisoformat(expires) < today:
                return False
        except ValueError:
            return False
    return True


def clean(item):
    return {
        "id": item["id"],
        "reason": str(item.get("reason") or ""),
        "updatedAt": str(item.get("updatedAt") or ""),
        "expiresAt": str(item.get("expiresAt") or ""),
    }


def build(old, today):
    try:
        max_count = int(old.get("maxCount") or MAX_COUNT)
    except (TypeError, ValueError):
        max_count = MAX_COUNT
    max_count = min(MAX_COUNT, max(1, max_count))

    manual = []
    for item in old.get("manual") or []:
        if not valid_manual(item, today):
            continue
        if any(m["id"] == item["id"] for m in manual):
            continue
        manual.append(clean(item))
        if len(manual) >= max_count:
            break

    slots = max_count - len(manual)
    auto = []
    if slots > 0:
        used = {m["id"] for m in manual}
        for cand in fresh_data_candidates(today) + seasonal_candidates(today):
            if len(auto) >= slots:
                break
            if cand["id"] in used:
                continue
            used.add(cand["id"])
            auto.append(clean(cand))

    return {"maxCount": max_count, "manual": manual, "auto": auto}


def main():
    parser = argparse.ArgumentParser(description="꿀통(🍯) 배지 데이터 갱신")
    parser.add_argument("--date", help="기준일 강제 지정 (YYYY-MM-DD, 시험용)")
    parser.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 결과만 출력")
    args = parser.parse_args()

    today = datetime.date.fromisoformat(args.date) if args.date else kst_today()

    old = {}
    if DATA_FILE.exists():
        try:
            old = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            if not isinstance(old, dict):
                old = {}
        except Exception as e:
            print(f"[warn] 기존 honey-picks.json 읽기 실패, 새로 작성: {e}", file=sys.stderr)

    built = build(old, today)

    unchanged = (
        isinstance(old, dict)
        and old.get("maxCount") == built["maxCount"]
        and old.get("manual") == built["manual"]
        and old.get("auto") == built["auto"]
        and str(old.get("updatedAt") or "")
    )

    print(f"date={today.isoformat()} maxCount={built['maxCount']}")
    print("manual:", [(m["id"], m["expiresAt"]) for m in built["manual"]])
    print("auto:", [(a["id"], a["updatedAt"], a["expiresAt"]) for a in built["auto"]])

    if unchanged:
        print("No changes -> public/honey-picks.json 그대로 둠")
        return 0

    payload = {"updatedAt": today.isoformat(), **built}
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.dry_run:
        print(text)
        return 0
    tmp = DATA_FILE.with_suffix(".json.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(DATA_FILE)
    print("Updated public/honey-picks.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

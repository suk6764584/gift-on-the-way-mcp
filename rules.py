"""가는 길 쿠폰 — 선물함 쿠폰 × 일정 동네 판정 엔진(입력만으로 계산, 상태 없음).

빌더 에이전트가 카카오 공식 도구로 모은 값을 넘기면 이 엔진이 정한다.
  선물하기 CheckGiftBox(expiringSoon/received) → gifts
  톡캘린더 GetEvent → events, GetCurrentTime → today
  카카오맵 SearchPlaceByKeywordOpen("<동네> <브랜드>") 결과 → stores(있음/없음 또는 결과 목록)
  결과 할 일은 톡캘린더 CreateTask(사용자 확인 뒤)로 등록

기준 원문: projects/bemyagent_2026/law/공정위_신유형상품권_표준약관_개정_20250916.txt
  K1 제7조 ⑤ 유효기간이 지나도 구매일(또는 최종 충전일)로부터 5년까지 미사용 잔액 반환 청구
  K2 반환 비율: 상품권 금액 5만원 이하 90%, 5만원 초과 95%, 적립금(포인트 등)으로 받으면 100%(적립금 제도가 있을 때)
  K3 제5조 ⑤ 발행자는 만료 30일 전 포함 3번 이상 만료·연장 방법·반환 비율을 알림
  K4 제5조 ④ 고객은 유효기간 내에 연장을 요청할 수 있고 발행자는 특별한 사유가 없으면 3개월 단위로 연장
     (공정위 표준약관 게시판 전문 2025.9.11. 개정본과 12-04 대조), 발행사 약관에 연장 불가가 적혀 있으면 그 약관이 먼저

사용자에게 보이는 text 에는 규칙 번호를 넣지 않는다(rule 칸에만).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

SOURCE = "공정위 신유형 상품권 표준약관 제10073호(2025년 9월 개정) 제5조 ⑤·제7조 ⑤"
LIMIT_WON = 50_000
KST = timezone(timedelta(hours=9))


class InputError(ValueError):
    """사용자·에이전트에게 그대로 보여 줄 입력 안내."""


def _d(s: str) -> date:
    """「2026-12-03」 또는 ISO 날짜시각(「2026-12-02T15:30:00Z」·「…+09:00」)을 한국 날짜로."""
    s = str(s).strip()
    if len(s) == 10:
        return date.fromisoformat(s)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:
        dt = dt.astimezone(KST)
    return dt.date()


def _norm(s: str) -> str:
    return "".join(str(s).split()).lower()


ALIASES = [  # 같은 브랜드의 다른 표기(사용자 오타·영문·줄임)
    ["배스킨라빈스", "베스킨라빈스"], ["투썸플레이스", "투썸"], ["CU", "씨유"], ["GS25", "지에스25"],
    ["BBQ", "비비큐"], ["bhc", "비에이치씨"], ["이디야커피", "이디야"], ["파리바게뜨", "파리바게트"],
    ["던킨", "던킨도너츠"], ["메가MGC커피", "메가커피"], ["세븐일레븐", "7-ELEVEn"], ["맥도날드", "McDonald's"],
]
_SUFFIX = ("커피", "치킨", "카페", "플레이스")


def brand_forms(brand: str) -> list[str]:
    """브랜드 비교용 표기 모음(공백 없앰·소문자). 「교촌치킨」 → 「교촌」처럼 흔한 꼬리말을 뗀 것도 넣는다."""
    b = _norm(brand)
    forms = {b}
    for grp in ALIASES:
        if b in {_norm(x) for x in grp}:
            forms |= {_norm(x) for x in grp}
    for suf in _SUFFIX:
        if b.endswith(suf) and len(b) - len(suf) >= 2:
            forms.add(b[: -len(suf)])
    return sorted(forms)


def _has_store(v, brand: str) -> bool:
    """카카오맵 검색 결과 판정: True/False 그대로, 목록이면 장소 이름에 브랜드(다른 표기 포함)가 든 곳이 하나라도 있는지, 숫자면 0 초과."""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v > 0
    if isinstance(v, list):
        forms = [f for f in brand_forms(brand) if f]
        for it in v:
            raw = str((it.get("place_name") or it.get("name") or "") if isinstance(it, dict) else it)
            name, toks = _norm(raw), [t.lower() for t in raw.split()]
            # 두 글자 이하 표기(CU)는 낱말이 같을 때만 — 「CUCINA」 같은 가게를 잘못 잡지 않게
            if any((f in toks) if len(f) <= 2 else (f in name) for f in forms):
                return True
        return False
    return bool(v)


def map_link(area: str, brand: str) -> str:
    """카카오맵 검색 링크(「<동네> <브랜드>」 검색 화면으로 열림)."""
    return "https://map.kakao.com/link/search/" + quote(f"{area} {brand}")


WALK_M_PER_MIN = 67   # 걷는 빠르기 시속 4km
WEEKDAYS = "월화수목금토일"


def matching(v, brand: str) -> list[dict]:
    """검색 결과 목록에서 브랜드(다른 표기 포함)가 맞는 장소만, 받은 순서대로."""
    if not isinstance(v, list):
        return []
    return [it for it in v if isinstance(it, dict) and _has_store([it], brand)]


def store_card(it: dict) -> dict | None:
    """매장 하나를 지도 카드로: 이름·주소·카카오맵 지도 링크·길찾기 링크, 거리를 알면 m 와 걸어서 몇 분. 좌표가 없으면 None."""
    name = str(it.get("place_name") or it.get("name") or "").strip()
    x, y = str(it.get("x") or ""), str(it.get("y") or "")
    if not (name and x and y):
        return None
    card = {"name": name, "address": it.get("road_address_name") or it.get("address_name") or "",
            "map_link": f"https://map.kakao.com/link/map/{quote(name)},{y},{x}",
            "route_link": f"https://map.kakao.com/link/to/{quote(name)},{y},{x}"}
    if it.get("place_url"):
        card["place_url"] = it["place_url"]
    if isinstance(it.get("distance"), int):
        card["distance_m"] = it["distance"]
        card["walk_min"] = max(1, math.ceil(it["distance"] / WALK_M_PER_MIN))
    return card


def _card_for(stores: dict, key: str, brand: str) -> dict | None:
    for it in matching(stores.get(key), brand):
        c = store_card(it)
        if c:
            return c
    return None


def _card_text(c: dict) -> str:
    walk = f", 걸어서 {c['walk_min']}분" if "walk_min" in c else ""
    return f"{c['name']}({c['address']}{walk})" if c.get("address") else f"{c['name']}{walk}"


def refund(face: int, balance: int | None = None) -> dict:
    """K2 반환액(원 단위 버림). 비율은 상품권 금액으로 가르고 잔액에 곱한다."""
    bal = face if balance is None else balance
    rate = 90 if face <= LIMIT_WON else 95
    return {"rate_cash": rate, "cash": bal * rate // 100, "points": bal, "rule": "K2",
            "text": f"현금으로 받으면 {rate}%인 {bal * rate // 100:,}원이에요. 적립금 제도가 있으면 적립금으로 100%인 {bal:,}원을 받아요"}


def _areas_for(day: date, events: list[dict], home: str | None, work: str | None) -> list[tuple[str, str]]:
    """그날 갈 동네 후보(근거 붙임): 일정 장소 → 장소 없는 일정이면 회사·집 동네."""
    out = []
    todays = [e for e in events if e.get("date") and _d(e["date"]) == day]
    for e in todays:
        if e.get("place"):
            out.append((e["place"], f"{e.get('title', '일정')} 장소"))
    if todays and not any(e.get("place") for e in todays):
        t0 = todays[0].get("title") or "그날"
        if work:
            out.append((work, f"{t0} 일정에 장소가 없어 회사 동네"))
        if home:
            out.append((home, f"{t0} 일정에 장소가 없어 집 동네"))
    return out


def plan_gift(g: dict, today: str, events: list[dict], home: str | None = None, work: str | None = None,
              stores: dict | None = None) -> dict:
    """쿠폰 하나 판정. stores: {"<동네> <브랜드>": 있음/없음 또는 카카오맵 결과 목록}(없으면 검색할 낱말을 돌려줌)."""
    t, exp = _d(today), _d(g["expires"])
    dday = (exp - t).days
    brand = (g.get("brand") or "").strip()
    stores = stores or {}
    base = {"id": g.get("id"), "name": g.get("name"), "brand": brand, "expires": exp.isoformat(), "d_day": dday}

    if dday < 0:  # 만료 후
        bought = g.get("purchased")
        if bought:
            b = _d(bought)
            try:
                limit = b.replace(year=b.year + 5)
            except ValueError:  # 2월 29일 구매
                limit = b.replace(year=b.year + 5, day=28)
            if t > limit:
                return {**base, "plan": "소멸", "rule": "K1",
                        "text": f"구매일 {b.isoformat()}부터 5년이 지나 반환을 청구할 수 없어요"}
            until = limit.isoformat()
            until_text = f"청구 기한은 {limit.year}년 {limit.month}월 {limit.day}일까지예요"
        else:
            until = "구매일로부터 5년"
            until_text = "청구 기한은 구매일로부터 5년이에요. 구매일을 알려 주면 날짜로 알려 드려요"
        if g.get("price") is None:
            return {**base, "plan": "반환 청구", "rule": "K1", "refund": None, "claim_until": until,
                    "text": f"만료된 지 {-dday}일 지났어요. 상품권 금액을 알려 주면 돌려받을 금액을 계산해요. {until_text}",
                    "task": {"content": f"{g.get('name')} 반환 청구(선물함 > 환불)", "due": t.isoformat()}}
        r = refund(int(g["price"]), g.get("balance"))
        return {**base, "plan": "반환 청구", "rule": "K1·K2", "refund": r, "claim_until": until,
                "text": f"만료된 지 {-dday}일 지났어요. {r['text']}. {until_text}",
                "task": {"content": f"{g.get('name')} 반환 청구(선물함 > 환불)", "due": t.isoformat()}}

    if not brand:
        return {**base, "plan": "사용처 확인", "rule": "-",
                "text": "브랜드를 알 수 없는 쿠폰이에요. 선물함에서 사용처를 확인해 알려 주세요"}

    # 후보: 만료 전 날짜순 일정 동네 → 마지막으로 회사·집 동네(만료일까지)
    cands = []
    day = t
    while day <= exp:
        for area, why in _areas_for(day, events, home, work):
            cands.append((day, area, why, False))
        day += timedelta(days=1)
    for area, why in ((work, "회사 동네"), (home, "집 동네")):
        if area:
            cands.append((exp, area, why, True))
    if not cands:
        return {**base, "plan": "동네 필요", "rule": "-",
                "text": "만료 전 일정에 장소가 없고 집·회사 동네도 몰라요. 자주 가는 동네 2곳을 알려 주세요"}
    unknown = list(dict.fromkeys(f"{a} {brand}" for _, a, _, _ in cands if f"{a} {brand}" not in stores))
    if unknown:  # 앞 후보부터 판단하려면 검색 결과가 다 있어야 함(두 단계, 같은 입력엔 같은 답)
        return {**base, "plan": "검색 필요", "rule": "-", "search": unknown,
                "text": "카카오맵에서 이 동네에 매장이 있는지 먼저 찾아 주세요: " + ", ".join(unknown)}
    for day, area, why, fallback in cands:
        if _has_store(stores.get(f"{area} {brand}"), brand):
            left = "오늘이 만료일이에요" if dday == 0 else ("만료까지 하루 남았어요" if dday == 1 else f"만료까지 {dday}일 남았어요")
            if fallback:
                head = (f"만료 전 일정이 있는 동네에는 {brand} 매장이 없어요. " if any(not fb for *_, fb in cands)
                        else "만료 전 일정에 갈 동네가 없어요. ")
                text = head + f"{why}인 {area}의 {brand}에서 {exp.month}월 {exp.day}일 만료일까지 쓰세요"
                content = f"{area} {brand}에서 {g.get('name')} 쓰기"
            elif why.endswith(" 장소"):
                text = f"{day.month}월 {day.day}일 {why[:-3]}에 가는 {area}의 {brand}에서 쓰세요. {left}"
                content = f"{area} 가는 길 {g.get('name')} 쓰기"
            else:  # 장소 없는 일정 날의 회사·집 동네
                text = f"{day.month}월 {day.day}일 {why}인 {area}의 {brand}에서 쓰세요. {left}"
                content = f"{area} 가는 길 {g.get('name')} 쓰기"
            out = {**base, "plan": "쓰기", "rule": "짝짓기", "date": day.isoformat(), "area": area, "why": why,
                   "map_link": map_link(area, brand), "text": text, "task": {"content": content, "due": day.isoformat()}}
            card = _card_for(stores, f"{area} {brand}", brand)
            if card:
                out["store"] = card
                out["text"] = text + f". 찾은 매장은 {_card_text(card)}예요"
            return out
    opens = max(t, exp - timedelta(days=30))   # 카카오 발행 교환권은 만료 30일 전부터 연장 신청(선물하기 안내, 12-04)
    text = (f"만료 전 갈 동네에 {brand} 매장이 없어요. {exp.month}월 {exp.day}일 만료 전에 선물함에서 유효기간 연장을 요청하세요. "
            "표준약관 기준으로 3개월 단위로 늘어나요")
    if opens > t:
        text += f". 카카오가 발행한 교환권은 {opens.month}월 {opens.day}일부터 연장 신청 버튼이 열려요"
    return {**base, "plan": "연장 요청", "rule": "K4", "extend_opens": opens.isoformat(), "text": text,
            "task": {"content": f"{g.get('name')} 유효기간 연장 요청(선물함)", "due": opens.isoformat()}}


def plan_all(gifts: list[dict], today: str, events: list[dict], home: str | None = None,
             work: str | None = None, stores: dict | None = None) -> dict:
    """만료가 가까운 순서로 모두 판정."""
    order = sorted(gifts, key=lambda g: (_d(g["expires"]), str(g.get("id"))))
    rows = [plan_gift(g, today, events, home, work, stores) for g in order]
    search = list(dict.fromkeys(k for r in rows for k in r.get("search", [])))
    plan = sorted(((r["date"], r["area"], r["brand"], r["name"]) for r in rows if r.get("plan") == "쓰기"))
    schedule = [{"date": d, "weekday": WEEKDAYS[_d(d).weekday()], "area": a, "brand": b, "name": n} for d, a, b, n in plan]
    out = {"today": _d(today).isoformat(), "rows": rows, "search_first": search, "source": SOURCE, "schedule": schedule,
           "footer": "연장·환불은 본인 확인이 필요해 선물함에서 직접 신청해요. 할 일은 캘린더 추가 링크로 만들어 드려요."}
    if schedule:
        out["schedule_text"] = "이번 쓸 날: " + " / ".join(
            f"{_d(s['date']).month}월 {_d(s['date']).day}일({s['weekday']}) {s['area']} {s['brand']} {s['name']}" for s in schedule)
    return out


def plan_here(gifts: list[dict], today: str, here: str, stores: dict | None = None) -> dict:
    """「지금 ○○인데 쓸 쿠폰 있어?」 캘린더 없이 지금 동네에서 바로 쓸 쿠폰(만료 가까운 순)."""
    t = _d(today)
    stores = stores or {}
    live = sorted([g for g in gifts if _d(g["expires"]) >= t and (g.get("brand") or "").strip()],
                  key=lambda g: (_d(g["expires"]), str(g.get("id"))))
    unknown = list(dict.fromkeys(f"{here} {g['brand'].strip()}" for g in live
                                 if f"{here} {g['brand'].strip()}" not in stores))
    if unknown:
        return {"today": t.isoformat(), "here": here, "plan": "검색 필요", "search": unknown,
                "text": "카카오맵에서 이 동네에 매장이 있는지 먼저 찾아 주세요: " + ", ".join(unknown)}
    use = []
    for g in live:
        b = g["brand"].strip()
        if not _has_store(stores.get(f"{here} {b}"), b):
            continue
        row = {"id": g.get("id"), "name": g.get("name"), "brand": b, "expires": _d(g["expires"]).isoformat(),
               "d_day": (_d(g["expires"]) - t).days, "map_link": map_link(here, b)}
        card = _card_for(stores, f"{here} {b}", b)
        if card:
            row["store"] = card
        use.append(row)
    skipped = [g.get("name") for g in gifts if not (g.get("brand") or "").strip()]
    text = (f"지금 {here}에서 쓸 수 있는 쿠폰은 {len(use)}장이에요. " + ", ".join(f"{u['brand']} {u['name']} D-{u['d_day']}" for u in use)
            if use else f"지금 {here}에서 쓸 수 있는 쿠폰이 없어요")
    cards = [f"{u['brand']}는 {_card_text(u['store'])}" for u in use if u.get("store")]
    if cards:
        text += ". 찾은 매장: " + ", ".join(cards)
    return {"today": t.isoformat(), "here": here, "plan": "지금 여기", "use": use, "brand_unknown": skipped, "text": text}

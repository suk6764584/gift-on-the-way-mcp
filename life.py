"""가는 길 쿠폰 — 기프티콘을 받은 뒤의 순서(받음 → 바로 씀 → 나중에 씀 → 안 씀)마다 생기는 불편을 푸는 도구(입력만으로 계산, 상태 없음).

근거
  한국소비자원 상품권 피해구제 2019~2022년 1,399건: 기간 안에 못 써 환급 요구 902건(64.4%), 환급 거부 9.4%, 이용 거절 9.1%
    (쿠키뉴스 2023-09-11, 송석준 의원실이 소비자원에서 받은 자료)
  공정위 신유형 상품권 표준약관 제10073호 제6조(사용)·제7조(환불) 원문: projects/bemyagent_2026/law/ftc_src/

도구
  organize      캘린더 쿠폰함: 만료순 정리, 쿠폰마다 만료 7일 전 알림 일정 링크, 지난 쿠폰은 돌려받을 금액
  course        쿠폰 코스: 여러 장을 식사 → 카페 → 디저트 → 편의점 순으로, 앞 매장에서 가까운 매장끼리 잇고 카카오맵 경유 길찾기 링크 하나
  keep_or_refund 안 쓸 때 비교: 7일 안 전액 환불, 금액권 사용 비율 문턱(60%, 1만 원 이하 80%), 현금·포인트 환불을 원 단위로
  counter       매장에서 거절당했을 때: 조문 원문, 매장에 할 말, 다음 행동
"""
from __future__ import annotations

import math
from datetime import timedelta
from urllib.parse import quote, urlencode

import rules

STEP = ["식사", "영화", "카페", "디저트", "편의점", "기타"]   # 12-09 QA: 영화 관람권을 30분으로 잡던 것
STAY_MIN = {"식사": 50, "영화": 130, "카페": 40, "디저트": 20, "편의점": 10, "기타": 30}
_KIND = {
    "식사": ["교촌", "BBQ", "bhc", "굽네", "맥도날드", "버거킹", "롯데리아", "KFC", "맘스터치", "도미노피자", "피자헛",
           "서브웨이", "본죽", "아웃백", "빕스", "노랑통닭", "처갓집", "푸라닭", "60계"],
    "카페": ["스타벅스", "투썸플레이스", "이디야커피", "메가MGC커피", "빽다방", "컴포즈커피", "할리스", "커피빈", "폴바셋",
           "공차", "파스쿠찌", "엔제리너스", "탐앤탐스", "더벤티"],
    "디저트": ["배스킨라빈스", "설빙", "던킨", "파리바게뜨", "뚜레쥬르", "크리스피크림", "노티드", "와플대학"],
    "편의점": ["CU", "GS25", "세븐일레븐", "이마트24"],
    "영화": ["CGV", "메가박스", "롯데시네마", "씨네Q"],
}
WALK_DETOUR = 1.25   # 직선 거리를 걷는 길로 바꾸는 어림값(골목·횡단보도)


def step_of(brand: str) -> str:
    forms = set(rules.brand_forms(brand))
    for step, names in _KIND.items():
        for n in names:
            if forms & set(rules.brand_forms(n)):
                return step
    return "기타"


def _meters(a: tuple[float, float], b: tuple[float, float]) -> float:
    """두 좌표(위도, 경도) 사이 직선 거리(m)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def _walk_min(m: float) -> int:
    return max(1, math.ceil(m * WALK_DETOUR / rules.WALK_M_PER_MIN))


def _hm(s: str | None) -> int | None:
    if not s:
        return None
    h, _, m = str(s).strip().partition(":")
    return int(h) * 60 + int(m or 0)


def _clock(minutes: int) -> str:
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


# ── 나중에 씀: 쿠폰 코스 ─────────────────────────────────────────────

def course(gifts: list[dict], today: str, here: str, center: dict | None, stores: dict, start: str | None = None) -> dict:
    """center: {"place_name","x","y"}(동네 자리), stores: {브랜드: 그 둘레 검색 결과 목록}. 같은 입력엔 같은 답."""
    t = rules._d(today)
    live = [g for g in gifts if (g.get("brand") or "").strip() and not rules.app_use(g) and rules._d(g["expires"], t) >= t]
    gone = [rules.label(g.get("brand"), g.get("name")) for g in gifts
            if g.get("expires") and rules._d(g["expires"], t) < t]   # 12-09 QA: 만료 쿠폰을 말없이 뺐음
    if not live:
        raise rules.InputError("코스로 엮을 쿠폰이 없어요. 매장에서 쓰는 쿠폰의 브랜드와 유효기간을 넣어 주세요")
    live.sort(key=lambda g: (STEP.index(step_of(g["brand"])), rules._d(g["expires"], t), str(g.get("id"))))
    # 한 코스에 종류마다 한 곳: 만료가 가까운 쿠폰부터 보고 매장이 있는 첫 쿠폰을 고른다.
    # 같은 종류가 더 있으면 다음 코스로 돌린다(카페 셋을 잇달아 넣지 않게, 12-05 QA)
    later = []
    if not center or not (center.get("x") and center.get("y")):
        return {"plan": "동네 확인", "here": here,
                "text": f"「{here}」 자리를 지도에서 찾지 못했어요. 역 이름으로 알려 주세요. 예: 「홍대입구역에서 코스 짜 줘」"}
    pos = (float(center["y"]), float(center["x"]))
    clock = _hm(start)
    stops, missing, used = [], [], set()
    done_step = set()
    for g in live:
        b = g["brand"].strip()
        step = step_of(b)
        if step in done_step and step != "기타":
            later.append(rules.label(b, g.get("name")))
            continue
        cands = [it for it in rules.matching(stores.get(b) or [], b) if it.get("x") and it.get("y")]
        cands = [it for it in cands if (it.get("place_name"), it.get("x")) not in used]
        if not cands:
            missing.append(rules.label(b, g.get("name")))
            continue
        done_step.add(step)
        best = min(cands, key=lambda it: (_meters(pos, (float(it["y"]), float(it["x"]))), it.get("place_name", "")))
        m = _meters(pos, (float(best["y"]), float(best["x"])))
        used.add((best.get("place_name"), best.get("x")))
        card = rules.store_card({**best, "distance": None})
        nm = (g.get("name") or "").strip()
        if nm and any(rules._norm(nm).startswith(f) for f in rules.brand_forms(b) if f):
            nm = nm[len(nm.split()[0]):].strip() if " " in nm else ""
        stop = {"order": len(stops) + 1, "step": step, "brand": b, "label": rules.label(b, g.get("name")), "name": nm,
                "expires": rules._d(g["expires"], t).isoformat(), "d_day": (rules._d(g["expires"], t) - t).days,
                "store": card, "walk_min": _walk_min(m), "walk_m": round(m)}
        if clock is not None:
            clock += stop["walk_min"]
            stop["arrive"] = _clock(clock)
            clock += STAY_MIN[step]
        stops.append(stop)
        pos = (float(best["y"]), float(best["x"]))
    if not stops:
        return {"plan": "매장 없음", "here": here, "missing": missing,
                "text": f"{center.get('place_name', here)} 둘레 2km 안에서 쿠폰 매장을 찾지 못했어요: " + ", ".join(missing)}
    pts = [(center.get("place_name") or here, center["y"], center["x"])] + [
        (s["store"]["name"], s["store"]["map_link"].rsplit(",", 2)[1], s["store"]["map_link"].rsplit(",", 1)[1]) for s in stops[:4]]
    link = "https://map.kakao.com/link/by/walk/" + "/".join(f"{quote(str(n))},{la},{lo}" for n, la, lo in pts)
    total = sum(s["walk_min"] for s in stops)
    head = f"{center.get('place_name', here)}에서 출발하는 쿠폰 코스예요. 걷는 시간은 모두 약 {total}분이에요"
    lines = []
    for s in stops:
        at = f"{s['arrive']} " if "arrive" in s else ""
        what = s["name"] or "쿠폰"
        kind = "" if s['step'] == "기타" else f"{s['step']} "   # 12-09 QA: 「기타 CGV」
        lines.append(f"{s['order']}. {at}{kind}{s['store']['name']}(걸어서 {s['walk_min']}분) {what} {rules.dd(s['d_day'])}")
    text = head + ". " + " → ".join(lines)
    if missing:
        text += ". 둘레 2km 안에 매장이 없어 뺀 쿠폰: " + ", ".join(missing)
    if later:
        text += ". 같은 종류가 겹쳐 다음 코스로 남긴 쿠폰: " + ", ".join(later)
    if gone:
        text += ". 이미 만료돼 코스에서 뺀 쿠폰: " + ", ".join(gone)
    if clock is not None and clock >= 24 * 60:   # 12-09 QA: 밤 11시 반 시작 코스가 자정을 넘김
        text += ". 코스가 자정을 넘겨요. 매장 영업시간을 확인하고 오늘 만료인 쿠폰은 자정 전에 쓰세요"
    if len(stops) > 4:
        text += ". 길찾기 링크에는 앞 4곳만 들어가요"
    return {"plan": "쿠폰 코스", "here": here, "center": center.get("place_name"), "stops": stops, "missing": missing, "later": later,
            "total_walk_min": total, "route_link": link, "text": text,
            "note": "걷는 시간은 직선 거리에 1.25배를 곱한 어림값이에요. 길찾기 링크를 열면 카카오맵이 실제 길로 다시 재요."}


# ── 받음: 캘린더 쿠폰함 ─────────────────────────────────────────────

def _allday(title: str, day, details: str) -> str:
    q = {"action": "TEMPLATE", "text": title, "dates": f"{day:%Y%m%d}/{day + timedelta(days=1):%Y%m%d}", "details": details}
    return "https://calendar.google.com/calendar/render?" + urlencode(q, safe="/")


def organize(gifts: list[dict], today: str) -> dict:
    """만료순 정리와 쿠폰마다 만료 7일 전 알림 일정 링크(이미 7일 안이면 오늘). 지난 쿠폰은 돌려받을 금액."""
    t = rules._d(today)
    rows = []
    nodate = [rules.label(g.get("brand"), g.get("name")) for g in gifts if not g.get("expires")]
    gifts = [g for g in gifts if g.get("expires")]
    for g in sorted(gifts, key=lambda g: (rules._d(g["expires"], t), str(g.get("id")))):
        exp = rules._d(g["expires"], t)
        b = (g.get("brand") or "").strip()
        lab = rules.label(b, g.get("name"))
        d = (exp - t).days
        row = {"id": g.get("id"), "label": lab, "expires": exp.isoformat(), "d_day": d}
        ex = rules.excluded(g)
        if ex:
            row["excluded"] = ex
        if d < 0:
            p = rules.plan_gift(g, today, [])
            row.update(state="만료", text=p["text"], refund=p.get("refund"))
            row["calendar_link"] = _allday(f"[쿠폰 반환 청구] {lab}", t,
                                           "선물함에서 그 쿠폰을 열고 「취소/환불」을 눌러요. 구매일로부터 5년까지 청구할 수 있어요.")
            rows.append(row)
            continue
        remind = max(t, exp - timedelta(days=7))
        tips = [f"{rules.md(exp, t)}까지예요."]
        if rules.app_use(g):
            tips.append("앱이나 누리집에서 쓰는 쿠폰이에요.")
        elif b:
            tips.append(f"매장 찾기: https://map.kakao.com/link/search/{quote(b)}")
        if ex:
            tips.append(f"{rules.EXCLUDED[ex]}이라 연장과 환불은 발행사 약관을 따라요.")
        else:
            tips.append("못 쓰겠으면 유효기간 안에 선물함에서 연장을 요청해요(카카오 발행 교환권은 만료 30일 전부터, 3개월 단위).")
        row.update(state="보관", remind=remind.isoformat(),
                   calendar_link=_allday(f"[쿠폰 D-{(exp - remind).days}] {lab} {exp.month}/{exp.day}까지", remind, " ".join(tips)))
        rows.append(row)
    week = [r for r in rows if r["state"] == "보관" and r["d_day"] <= 7]
    month = [r for r in rows if r["state"] == "보관" and 7 < r["d_day"] <= 31]
    later = [r for r in rows if r["state"] == "보관" and r["d_day"] > 31]
    gone = [r for r in rows if r["state"] == "만료"]
    paid = [r for r in gone if not r.get("excluded")]
    back = sum((r.get("refund") or {}).get("cash", 0) for r in paid)
    parts = [f"쿠폰 {len(rows)}장을 만료가 가까운 순서로 정리했어요"] if rows else []
    if week:
        parts.append("7일 안에 만료: " + ", ".join(f"{r['label']} {rules.dd(r['d_day'])}" for r in week))
    if month:
        parts.append("한 달 안에 만료: " + ", ".join(f"{r['label']} {rules.dd(r['d_day'])}" for r in month))
    if later:
        parts.append("그 뒤 만료: " + ", ".join(f"{r['label']} {rules.dd(r['d_day'])}" for r in later))
    if paid:
        parts.append(f"이미 지난 쿠폰 {len(paid)}장" + (f"은 현금으로 모두 {back:,}원을 돌려받을 수 있어요" if back else "은 반환을 청구할 수 있어요"))
    if len(gone) > len(paid):   # 12-09 QA: 표준약관 적용 밖 쿠폰까지 「2장」으로 셈
        parts.append("표준약관 적용 밖이라 발행사 약관을 봐야 하는 지난 쿠폰: " + ", ".join(r["label"] for r in gone if r.get("excluded")))
    free = [r for r in rows if r.get("excluded") == "무상 제공" and r["state"] == "보관"]
    if free:
        parts.append("무상으로 받은 쿠폰은 환불이 안 될 수 있어 기간 안에 쓰는 게 좋아요: " + ", ".join(f"{r['label']} {rules.dd(r['d_day'])}" for r in free))
    if nodate:
        parts.append("유효기간을 몰라 빼 둔 쿠폰: " + ", ".join(nodate) + ". 유효기간을 알려 주면 함께 정리해요")
    if rows:
        parts.append("쿠폰마다 만료 7일 전 알림 일정 링크를 붙였어요. 링크를 열어 저장하면 내 캘린더가 쿠폰함이 돼요")
    return {"plan": "쿠폰함", "rows": rows, "no_date": nodate, "text": ". ".join(parts),
            "note": "바코드와 쿠폰 번호는 받지 않아요. 일정에는 브랜드, 상품명, 유효기간만 들어가요."}


# ── 안 씀: 쓰기·연장·환불 비교 ──────────────────────────────────────

def keep_or_refund(today: str, expires: str | None = None, price: int | None = None, balance: int | None = None,
                   purchased: str | None = None, kind: str | None = None, amount_type: str | None = None,
                   self_bought: bool | None = None) -> dict:
    """amount_type: 금액권 또는 교환권. 돈으로 비교해 고를 수 있게 한다.
    self_bought: 직접 산 쿠폰이면 True(7일 안 전액 환불이 내 몫). 선물로 받았으면 7일 안 취소는 보낸 사람이 해 돈이 보낸 사람에게 감."""
    t = rules._d(today)
    ex = rules.excluded({"kind": kind})
    if ex:
        return {"plan": "발행사 약관 확인", "excluded": ex, "options": [],
                "text": f"이 쿠폰은 {rules.EXCLUDED[ex]}이라 표준약관의 환불 비율이 적용되지 않아요. 쓰거나 연장할 수 있는지는 발행사 약관을 따라요. "
                        "선물함에서 쿠폰 화면의 유의사항을 확인하세요"}
    opts = []
    exp = rules._d(expires, t) if expires else None
    expired = exp is not None and exp < t
    if purchased:
        b = rules._d(purchased, t, past=True)
        if (t - b).days <= 7 and price:
            if self_bought:
                opts.append({"option": "7일 안 전액 환불", "won": int(price), "rule": "제7조 ①",
                             "text": f"산 지 {(t - b).days}일이라 7일 안이에요. 구매액 전부인 {int(price):,}원을 환불받을 수 있어요"})
            else:
                opts.append({"option": "보낸 사람 구매 취소", "won": None, "rule": "제7조 ①",
                             "text": f"구매한 지 {(t - b).days}일이라 7일 안이에요. 선물한 사람이 구매를 취소하면 {int(price):,}원 전부가 그 사람에게 돌아가요. "
                                     "받은 사람이 직접 받는 길은 아래와 같아요"})
    if not expired:
        if exp:
            opens = max(t, exp - timedelta(days=30))
            opts.append({"option": "연장", "won": None, "rule": "제5조 ④",
                         "text": f"{rules.md(exp, t)} 전까지 선물함에서 연장을 요청하면 3개월 단위로 늘어나요"
                                 + (f". 카카오가 발행한 쿠폰은 {rules.md(opens, t)}부터 연장 버튼이 열려요" if opens > t else "")})
        if amount_type == "금액권" and price:
            balance = int(price) if balance is None else balance
            p, bal = int(price), int(balance)
            spent = p - bal
            need_rate = 80 if p <= 10_000 else 60
            need = max(0, math.ceil(p * need_rate / 100) - spent)
            if need == 0:
                opts.append({"option": "잔액 환불", "won": bal, "rule": "제7조 ②",
                             "text": f"{round(spent / p * 100)}%를 써서 잔액 {bal:,}원을 돌려받을 수 있어요(카카오 발행 금액권은 수수료 없음)"})
            else:
                opts.append({"option": "조금 더 쓰고 잔액 환불", "won": bal - need, "rule": "제7조 ②",
                             "text": f"{need:,}원어치만 더 쓰면 사용 비율이 {need_rate}%를 넘어 남은 {bal - need:,}원을 돌려받을 수 있어요. "
                                     f"지금 바로 환불하면 카카오 발행 금액권은 수수료 10%가 붙어 {bal * 90 // 100:,}원이에요"})
        elif price:
            p = int(price)
            opts.append({"option": "현금 환불", "won": p * 90 // 100, "rule": "카카오 선물하기 안내",
                         "text": f"카카오 발행 교환권은 청약철회 기간 뒤 선물함에서 90%인 {p * 90 // 100:,}원을 현금으로 받아요"})
            opts.append({"option": "포인트 환불", "won": p, "rule": "카카오 선물하기 안내",
                         "text": f"쇼핑포인트로 받으면 100%인 {p:,}원이에요. 선물하기에서만 쓸 수 있어요"})
    else:
        if price:
            r = rules.refund(int(price), balance)
            opts.append({"option": "현금 반환", "won": r["cash"], "rule": "제7조 ⑤", "text": f"현금으로 받으면 {r['rate_cash']}%인 {r['cash']:,}원이에요"})
            opts.append({"option": "적립금 반환", "won": r["points"], "rule": "제5조 ⑤ 3호",
                         "text": f"적립금 제도가 있으면 100%인 {r['points']:,}원을 적립금으로 받아요"})
        else:
            opts.append({"option": "반환 청구", "won": None, "rule": "제7조 ⑤",
                         "text": "구매일로부터 5년까지 반환을 청구할 수 있어요. 금액을 알려 주면 돌려받을 돈을 계산해요"})
    money = [o for o in opts if o.get("won")]
    best = max(money, key=lambda o: o["won"]) if money else None
    text = ". ".join(o["text"] for o in opts) if opts else "쿠폰의 금액이나 유효기간을 알려 주면 쓰기, 연장, 환불을 돈으로 비교해 드려요"
    if best and len(money) > 1:
        text += f". 돈으로는 「{best['option']}」이 {best['won']:,}원으로 가장 많아요"
    return {"plan": "비교", "expired": expired, "options": opts, "best": best["option"] if best else None, "text": text,
            "note": "비율은 공정위 표준약관과 카카오 선물하기 안내 기준이에요. 발행사 약관이 다르면 발행사 약관이 먼저예요."}


# ── 바로 씀: 매장에서 거절당했을 때 ────────────────────────────────

COUNTER = {
    "할인 중": {"clause": "제6조 ②", "law": "고객은 발행자 등에서 판매하는 물품 등에 대하여 가격할인기간을 포함하여 언제든지 상품권을 사용할 수 있다. "
                                         "다만, 미리 신유형 상품권에 표시한 경우, 특정 매장 또는 물품 등에 대하여 상품권의 사용을 제한할 수 있다.",
              "say": "쿠폰 화면에 할인 기간 사용 제한이 적혀 있지 않으면, 표준약관상 할인 기간에도 쓸 수 있다고 알고 있어요."},
    "가격 인상 차액": {"clause": "제6조 ④", "law": "발행자 등은 수량이 기재된 물품 등의 제공시 원재료 가격상승 등 어떠한 이유로도 고객에게 추가대금을 요구할 수 없다.",
                 "say": "쿠폰에 적힌 메뉴 그대로라면, 표준약관상 가격이 올랐다는 이유로 차액을 낼 필요가 없다고 알고 있어요."},
    "품절": {"clause": "제7조 ④ 1호", "law": "상품권 상의 물품 등의 제공이 불가능하거나 제공에 필요한 통상적인 기간보다 현저히 지체되는 경우, "
                                       "고객의 요구에 따라 발행자 등은 해당 신유형 상품권과 동일한 금전적 가치의 신유형 상품권으로 즉시 교환하거나 구매액을 반환하여야 한다.",
           "say": "품절이면 같은 금액의 다른 상품으로 바꾸거나 구매액을 돌려받을 수 있다고 알고 있어요."},
    "잔액 문자": {"clause": "제6조 ③", "law": "금액형 신유형 상품권의 경우, 잔액 범위 내에서 사용 횟수에 제한 없이 사용가능하며 사용 시 사용금액만큼 차감된다. "
                                       "이때, 상품권 발행자 등은 … 잔액에 대하여 동일 신유형 상품권으로 사용할 수 있도록 추가의 이메일 또는 문자메시지 발송 등의 조치를 취해야 한다.",
              "say": "금액권 잔액은 여러 번 나눠 쓸 수 있고, 남은 금액은 다시 쓸 수 있게 보내 주셔야 한다고 알고 있어요."},
    "현금영수증": {"clause": "제6조 ⑤", "law": "고객이 신유형 상품권을 사용하면서 현금영수증 발급을 요구하는 경우 고객이 물품 및 용역을 제공받은 시점에 "
                                        "사용처(가맹점 등)에서 해당 물품 등에 대한 현금현수증을 발급하여야 한다.",
              "say": "상품권으로 받은 물품도 현금영수증을 발급해 주셔야 한다고 알고 있어요."},
    "이 매장 안 됨": {"clause": "제6조 ②", "law": "다만, 미리 신유형 상품권에 표시한 경우, 특정 매장 또는 물품 등에 대하여 상품권의 사용을 제한할 수 있다.",
                 "say": "쿠폰 화면에 사용 불가 매장으로 적혀 있지 않다면 쓸 수 있는 매장으로 알고 있어요."},
    "다른 메뉴로 바꾸기": {"clause": "제6조 ③", "law": "금액형 신유형 상품권의 경우, 잔액 범위 내에서 사용 횟수에 제한 없이 사용가능하며 사용 시 사용금액만큼 차감된다.",
                  "say": "금액권이면 잔액 안에서 다른 메뉴를 고르고 모자라는 만큼만 더 낼게요. 교환권이면 다른 메뉴로 바꾸고 차액을 내도 되는지 여쭤볼게요."},
    "추가 요금": {"clause": "제6조 ①", "law": "고객이 유효기간 내에 신유형 상품권의 금액 또는 수량의 범위 내에서 물품 등의 제공을 요구하는 경우 발행자 등은 즉시 해당 물품 등을 제공한다.",
              "say": "쿠폰에 적힌 범위 안에서는 추가 요금 없이 받을 수 있다고 알고 있어요."},
}
COUNTER_NEXT = ("그래도 안 되면 그 자리에서 쿠폰 화면과 영수증을 사진으로 남기고, 쿠폰 화면의 발행사(브랜드) 고객센터나 카카오 선물하기 고객센터에 알려요. "
                "해결이 안 되면 1372 소비자상담센터에서 상담과 피해구제를 신청할 수 있어요")


def counter(situation: str) -> dict:
    s = (situation or "").strip()
    c = COUNTER.get(s)
    if c is None:
        raise rules.InputError("situation 은 " + ", ".join(COUNTER) + " 가운데 하나")
    extra = ""
    if s == "다른 메뉴로 바꾸기":
        extra = (". 교환권을 다른 메뉴로 바꾸는 것은 표준약관에 정한 바가 없어 쿠폰 화면 유의사항과 매장 정책을 따라요. "
                 "금액권은 잔액 안에서 어떤 메뉴든 쓸 수 있고 남은 잔액은 다음에 다시 써요")
    if s == "이 매장 안 됨":
        extra = ". 사용 불가 매장으로 적혀 있으면 가까운 다른 매장을 찾아 드릴게요"
    return {"situation": s, "clause": c["clause"], "law": c["law"], "say": c["say"], "next": COUNTER_NEXT,
            "text": f"표준약관 {c['clause']} 기준으로 매장에 이렇게 말해 보세요. 「{c['say']}」 {COUNTER_NEXT}{extra}",
            "note": "표준약관은 권장 약관이라 쿠폰 화면의 유의사항(사용 제한 매장·상품)이 먼저예요. 이용 거절은 소비자원 상품권 피해구제의 9.1%예요.",
            "source": "공정위 신유형 상품권 표준약관 제10073호(2025년 9월 개정)"}

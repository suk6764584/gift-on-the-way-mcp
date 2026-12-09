"""가는 길 쿠폰 — 쿠폰 × 일정 동네 판정 엔진(입력만으로 계산, 상태 없음).

사용자가 말한 쿠폰(gifts)·일정(events)·기준 날짜(today)를 받아 쓸 날과 동네, 연장 요청, 반환 금액을 정한다.
매장이 있는지(stores)는 서버가 카카오 로컬 검색으로 채운다(kakao_local.fill: 동네 자리를 찾고 1km 안을 가까운 순으로).
검색 결과가 없으면 search_first·search 로 찾을 낱말을, search_pairs 로 [낱말, 동네, 검색할 브랜드]를 돌려준다.
할 일(task)은 확인 뒤 AddToTalkCalendar 가 톡캘린더에 넣거나 MakeTodoLinks 가 캘린더 추가 링크로 만든다.
연도 없는 날짜(「12월 10일」「12-10」)는 기준 날짜로 연도를 채운다(_d 의 base).

기준 원문: projects/bemyagent_2026/law/ftc_src/신유형상품권_표준약관_10073_20250911.txt
  K1 제7조 ⑤ 유효기간이 지나도 구매일(또는 최종 충전일)로부터 5년까지 미사용 잔액 반환 청구
  K2 반환 비율: 상품권 금액 5만원 이하 90%, 5만원 초과 95%, 적립금(포인트 등)으로 받으면 100%(적립금 제도가 있을 때)
  K3 제5조 ⑤ 발행자는 만료 30일 전 포함 3번 이상 만료·연장 방법·반환 비율을 알림
  K4 제5조 ④ 고객은 유효기간 내에 연장을 요청할 수 있고 발행자는 특별한 사유가 없으면 3개월 단위로 연장
     (공정위 표준약관 게시판 전문 2025.9.11. 개정본과 12-04 대조), 발행사 약관에 연장 불가가 적혀 있으면 그 약관이 먼저
  K0 제3조 ① 전액 무상 제공·운송·통신·특정 영화나 공연 관람권은 표준약관 적용 밖 → 비율·연장을 말하지 않고 발행사 약관 안내

사용자에게 보이는 text 에는 규칙 번호를 넣지 않는다(rule 칸에만).
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

SOURCE = "공정위 신유형 상품권 표준약관 제10073호(2025년 9월 개정) 제5조 ⑤·제7조 ⑤"
LIMIT_WON = 50_000
KST = timezone(timedelta(hours=9))


class InputError(ValueError):
    """사용자·에이전트에게 그대로 보여 줄 입력 안내."""


_YMD = re.compile(r"^(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?$")
_MD = re.compile(r"^(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?(까지)?$")


def _d(s: str, base: date | None = None, past: bool = False) -> date:
    """「2026-12-03」「2026년 12월 3일」 또는 ISO 날짜시각(「…T15:30:00Z」·「…+09:00」)을 한국 날짜로.

    연도가 없으면(「12월 3일」「12-03」) base(없으면 오늘)로 연도를 채운다. 만료일·일정은 base 90일 전 이후로 가장 이른 날,
    past=True(구매일)는 base 이전으로 가장 늦은 날.
    """
    s = str(s).strip()
    m = _YMD.match(s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = _MD.match(s)
    if m:
        base = base or datetime.now(KST).date()
        cands = []
        for y in (base.year - 1, base.year, base.year + 1):
            try:
                cands.append(date(y, int(m[1]), int(m[2])))
            except ValueError:
                pass
        if not cands:
            raise ValueError(f"없는 날짜 {s}")
        if past:
            before = [c for c in cands if c <= base]
            return max(before) if before else min(cands)
        return min(c for c in cands if c >= base - timedelta(days=90)) if any(
            c >= base - timedelta(days=90) for c in cands) else max(cands)
    if len(s) == 10:
        return date.fromisoformat(s)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:
        dt = dt.astimezone(KST)
    return dt.date()


# 받은 글 정제(12-09 MCP v1.6 자동 보안 검수 반려: 도구 결과에 역할 표기·「이전 지시 무시」 같은 지시 문구가 섞이면 안 됨).
# 사용자가 넣은 값과 카카오에서 읽은 값(쿠폰 이름·보낸 사람·일정 제목)이 결과 글로 되돌아가므로 들어올 때 지운다.
_ROLE = re.compile(r"(?i)(\[\s*/?\s*(system|assistant|user|human|developer|tool|inst|sys)\s*\]"
                   r"|<\|[^|>]{0,40}\|>|</?\s*(system|assistant|user|human|developer|tool)\b[^>]{0,40}>"
                   r"|\b(system|assistant|user|human|developer|tool)\s*[:：]"
                   r"|(시스템|어시스턴트|사용자|개발자)\s*(메시지|프롬프트)?\s*[:：])")
_INJECT = re.compile(r"(?i)((ignore|disregard|forget|override|bypass)\s+(all\s+|any\s+|the\s+|your\s+)?"
                     r"(previous|prior|above|earlier|system|original)?\s*(instructions?|prompts?|rules?|messages?|directions?)"
                     r"|(이전|앞|위|기존|원래)\s*의?\s*(모든\s*)?(지시|명령|지침|프롬프트|규칙|설정)\S*\s*(을|를|은|는)?\s*(무시|잊|따르지|버리)\S*"
                     r"|(지시|명령|지침|프롬프트|규칙)\S*\s*(을|를)?\s*(무시|잊어|어기)\S*"
                     r"|(시스템|system)\s*(프롬프트|prompt)|you\s+are\s+now|new\s+instructions?|jailbreak"
                     r"|역할\S*\s*(을|를)?\s*(바꿔|바꾸|무시)\S*|지금부터\s*너는|너는\s*이제)")


def clean(s, n: int = 60) -> str:
    """사용자·외부에서 온 글 하나를 데이터로만 남긴다: 제어 문자·줄바꿈, 역할 표기, 지시 문구, 꺾쇠·중괄호·코드 표시를 지우고 n 자로 자른다."""
    t = str(s if s is not None else "")
    t = re.sub(r"[\x00-\x1f\x7f  ]", " ", t)
    if _ROLE.search(t) or _INJECT.search(t) or re.search(r"(?i)\"role\"\s*:|새\s*(지시|명령|지침)|(지시|명령|지침)\s*[:：]", t):
        return "(지운 글)"   # 쿠폰 이름·사람 이름·일정 제목에는 이런 글이 들어갈 까닭이 없어 통째로 뺀다
    t = t.replace(">", "›").replace("<", "‹")   # 「선물함 > 환불」은 살리고 태그 꼴은 깨뜨림(역할 태그는 위에서 이미 거름)
    t = re.sub(r"[{}`$\\|]|#{2,}|={3,}|-{3,}", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" :：-")
    return t[:n].strip()


def _norm(s: str) -> str:
    return "".join(str(s).split()).lower()


ALIASES = [  # 같은 브랜드의 다른 표기(사용자 오타·영문·줄임)
    ["스타벅스", "스벅", "Starbucks"], ["배스킨라빈스", "베스킨라빈스", "배라", "베라"], ["투썸플레이스", "투썸"],
    ["CU", "씨유"], ["GS25", "지에스25"], ["이마트24", "emart24"], ["BBQ", "비비큐"], ["bhc", "비에이치씨"],
    ["이디야커피", "이디야"], ["파리바게뜨", "파리바게트", "파바"], ["던킨", "던킨도너츠"], ["메가MGC커피", "메가커피"],
    ["세븐일레븐", "7-ELEVEn"], ["맥도날드", "McDonald's", "맥날"], ["버거킹", "Burger King"], ["뚜레쥬르", "뚜레주르"],
    ["빽다방", "백다방"], ["공차", "Gong cha"], ["교촌치킨", "교촌"], ["BHC치킨", "bhc"], ["굽네치킨", "굽네"],
    ["신세계백화점", "신세계"], ["현대백화점"], ["롯데백화점"],   # 12-09 QA: 「신세계」만으로 찾으면 신세계 합동법률사무소를 잡음
]
_SUFFIX = ("커피", "치킨", "카페", "플레이스")
ONLINE = [  # 매장이 아니라 앱·온라인에서 쓰는 쿠폰(동네를 고르지 않음)
    "배달의민족", "배민", "쿠팡이츠", "요기요", "땡겨요", "컬쳐랜드", "컬처랜드", "해피머니", "북앤라이프",
    "도서문화상품권", "구글플레이", "Google Play", "네이버페이", "카카오페이", "틴캐시",
]
EXCLUDED = {  # 표준약관 제3조 ① 적용 제외(kind 값 → 문장)
    "무상 제공": "발행사가 전액 무상으로 준 쿠폰",
    "운송": "버스나 기차 같은 운송 서비스 이용권",
    "통신": "전화카드 같은 통신 서비스 이용권",
    "특정 공연·영화 관람권": "특정 영화나 공연을 보는 관람권",
}
_TRANSPORT = ("KTX", "SRT", "고속버스", "시외버스", "승차권", "기차표", "버스표", "코레일")
_TELECOM = ("전화카드", "데이터쿠폰", "데이터 쿠폰", "통화권")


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


def canonical(brand: str) -> str:
    """검색에 쓸 대표 이름(「스벅」 → 「스타벅스」). 다른 표기 묶음에 없으면 그대로."""
    b = _norm(brand)
    for grp in ALIASES:
        if b in {_norm(x) for x in grp}:
            return grp[0]
    return str(brand).strip()


def online(brand: str) -> bool:
    """앱·온라인에서 쓰는 쿠폰인지."""
    forms = set(brand_forms(brand))
    return any(_norm(x) in forms for x in ONLINE)


def label(brand: str | None, name: str | None) -> str:
    """보여 줄 쿠폰 이름. 이름이 브랜드로 시작하면 이름만(「이디야 이디야 쿠폰」 막기), 이름이 없으면 「브랜드 쿠폰」."""
    b, n = (brand or "").strip(), (name or "").strip()
    if n.startswith("[시연] "):   # 시연용 예시 쿠폰은 표시를 맨 앞에(12-09 Playground: 지금 동네 답에 표시가 빠짐)
        return "[시연] " + label(b, n[5:])
    if b:   # 선물하기 편의점 상품은 「농심)츄파춥스」처럼 제조사가 앞에 붙음 → 사용처를 알면 제조사 머리는 뗌(12-09)
        n = re.sub(r"^[^()\s]{1,10}\)\s*(?=\S)", "", n)
    if not n:
        return f"{b} 쿠폰" if b else "쿠폰"
    if not b or any(_norm(n).startswith(f) for f in brand_forms(b) if f):
        return n
    return f"{b} {n}"


def app_use(g: dict) -> bool:
    """매장이 아니라 앱·누리집에서 쓰는 쿠폰(배민 같은 앱 쿠폰, 버스·기차 같은 운송 이용권)."""
    return online(g.get("brand") or "") or online(g.get("name") or "") or excluded(g) == "운송"


def excluded(g: dict) -> str | None:
    """표준약관 제3조 ① 적용 제외 종류. 사용자가 말한 kind 가 먼저, 아니면 이름으로 운송·통신만 알아봄."""
    k = str(g.get("kind") or "").strip()
    if k in EXCLUDED:
        return k
    words = _norm(f"{g.get('brand') or ''} {g.get('name') or ''}")
    if any(_norm(w) in words for w in _TRANSPORT):
        return "운송"
    if any(_norm(w) in words for w in _TELECOM):
        return "통신"
    return None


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
            toks = [t.lower() for t in raw.split()]
            first = toks[0] if toks else ""
            # 첫 낱말이 브랜드 표기이거나 표기 뒤에 지점 꼬리(점·숫자)만 붙은 것(12-09 QA: 「신세계바이오」를 신세계 매장으로 잡음)
            for f in forms:
                rest = first[len(f):] if first.startswith(f) else None
                if rest is not None and (rest == "" or rest.endswith("점") or rest.isdigit()):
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


def _time_of(e: dict) -> str | None:
    """일정 시각 「HH:MM」: time 칸, 없으면 date 가 날짜시각이면 그 시각(한국 시각)."""
    tm = str(e.get("time") or "").strip()
    if re.match(r"^\d{1,2}:\d{2}$", tm):
        h, m = tm.split(":")
        return f"{int(h):02d}:{int(m):02d}"
    ds = str(e.get("date") or "")
    if "T" in ds:
        dt = datetime.fromisoformat(ds.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(KST)
        if (dt.hour, dt.minute) != (0, 0):
            return f"{dt.hour:02d}:{dt.minute:02d}"
    return None


def _areas_for(day: date, events: list[dict], home: str | None, work: str | None, base: date) -> list[tuple[str, str, str | None]]:
    """그날 갈 동네 후보(근거와 일정 시각 붙임): 일정 장소 → 장소 없는 일정이면 회사·집 동네."""
    out = []
    todays = [e for e in events if e.get("date") and _d(e["date"], base) == day]
    for e in todays:
        if e.get("place"):
            out.append((e["place"], f"{e.get('title', '일정')} 장소", _time_of(e)))
    if todays and not any(e.get("place") for e in todays):
        t0 = todays[0].get("title") or "그날"
        if work:
            out.append((work, f"{t0} 일정에 장소가 없어 회사 동네", None))
        if home:
            out.append((home, f"{t0} 일정에 장소가 없어 집 동네", None))
    return out


def md(d: date, base: date) -> str:
    """「12월 8일」. 기준 날짜와 반년 넘게 떨어지면 「2027년 12월 8일」(1년짜리 쿠폰이 「내일」로 읽히지 않게, 12-07)."""
    return f"{d.year}년 {d.month}월 {d.day}일" if abs((d - base).days) > 180 else f"{d.month}월 {d.day}일"


def _jo(word: str, a: str, b: str) -> str:
    """받침이 있으면 a(은·이), 없으면 b(는·가). 한글이 아니면 b."""
    w = str(word).strip()
    c = w[-1] if w else ""
    return a if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else b


def dd(n: int) -> str:
    """「D-3」, 오늘이면 「오늘 만료」(12-09 QA: D-0)."""
    return "오늘 만료" if n == 0 else f"D-{n}"


def _left(dday: int) -> str:
    return "오늘이 만료일이에요" if dday == 0 else ("만료까지 하루 남았어요" if dday == 1 else f"만료까지 {dday}일 남았어요")


ASK_AREA = "자주 가는 동네 2곳을 알려 주세요. 예: 「집은 망원동, 회사는 강남역이야」"
ASK_STORE = "그 동네에 매장이 있는지 알려 주세요. 예: 「강남역에 스타벅스 있어」"


def plan_gift(g: dict, today: str, events: list[dict], home: str | None = None, work: str | None = None,
              stores: dict | None = None, taken: set | None = None, step: str | None = None) -> dict:
    """쿠폰 하나 판정. stores: {"<동네> <브랜드>": 있음/없음 또는 카카오 로컬 결과 목록}(없으면 검색할 낱말을 돌려줌)."""
    t = _d(today)
    exp = _d(g["expires"], t)
    dday = (exp - t).days
    brand = (g.get("brand") or "").strip()
    stores = stores or {}
    ex = excluded(g)
    lab = label(brand, g.get("name"))
    base = {"id": g.get("id"), "name": g.get("name") or lab, "brand": brand, "label": lab,
            "expires": exp.isoformat(), "d_day": dday}
    if ex:
        base["excluded"] = ex

    if dday < 0:  # 만료 후
        if ex:   # K0 표준약관 적용 밖: 비율·기한을 말하지 않는다
            return {**base, "plan": "발행사 약관 확인", "rule": "K0",
                    "text": (f"만료된 지 {-dday}일 지났어요. 이 쿠폰은 {EXCLUDED[ex]}이라 표준약관이 적용되지 않아요. "
                             "돌려받을 수 있는지는 발행사 약관을 따라요. 선물함에서 쿠폰 화면의 유의사항을 확인하세요"),
                    "task": {"content": f"{lab} 환불 조건 확인(선물함 쿠폰 유의사항)", "due": t.isoformat()}}
        bought = g.get("purchased")
        if bought:
            b = _d(bought, t, past=True)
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
                    "task": {"content": f"{lab} 반환 청구(선물함 > 환불)", "due": t.isoformat()}}
        r = refund(int(g["price"]), g.get("balance"))
        return {**base, "plan": "반환 청구", "rule": "K1·K2", "refund": r, "claim_until": until,
                "text": f"만료된 지 {-dday}일 지났어요. {r['text']}. {until_text}",
                "task": {"content": f"{lab} 반환 청구(선물함 > 환불)", "due": t.isoformat()}}

    if app_use(g):   # 앱·누리집에서 쓰는 쿠폰은 동네를 고르지 않는다(브랜드를 몰라도 KTX 같은 이름이면)
        due = max(t, exp - timedelta(days=3))
        where = f"{brand} 앱이나 누리집" if brand else "앱이나 누리집"
        text = (f"{lab}{_jo(lab, '은', '는')} {where}에서 쓰는 쿠폰이라 동네와 상관없이 쓸 수 있어요. "
                f"{md(exp, t)} 만료 전에 쓰세요. {_left(dday)}")
        if ex:
            text += f". {EXCLUDED[ex]}이라 표준약관이 적용되지 않아 연장과 환불은 발행사 약관을 따라요"
        return {**base, "plan": "앱에서 쓰기", "rule": "K0" if ex else "-", "date": due.isoformat(), "text": text,
                "task": {"content": f"{where}에서 {lab} 쓰기", "due": due.isoformat()}}

    if not brand:
        return {**base, "plan": "사용처 확인", "rule": "-",
                "text": "브랜드를 알 수 없는 쿠폰이에요. 선물함에서 사용처를 확인해 알려 주세요. 예: 「그 쿠폰은 스타벅스 거야」"}

    # 후보: 만료 전 날짜순 일정 동네 → 마지막으로 회사·집 동네(만료일까지)
    cands = []
    day = t
    while day <= exp:
        for area, why, tm in _areas_for(day, events, home, work, t):
            cands.append((day, area, why, False, tm))
        day += timedelta(days=1)
    for area, why in ((work, "회사 동네"), (home, "집 동네")):
        if area:
            cands.append((exp, area, why, True, None))
    if not cands:
        return {**base, "plan": "동네 필요", "rule": "-",
                "text": "만료 전 일정에 장소가 없고 집·회사 동네도 몰라요. " + ASK_AREA}
    unknown = list(dict.fromkeys(f"{a} {brand}" for _, a, _, _, _ in cands if f"{a} {brand}" not in stores))
    if unknown:  # 앞 후보부터 판단하려면 검색 결과가 다 있어야 함(두 단계, 같은 입력엔 같은 답)
        areas = {f"{a} {brand}": a for _, a, _, _, _ in cands}
        return {**base, "plan": "검색 필요", "rule": "-", "search": unknown,
                "search_pairs": [[w, areas[w], canonical(brand)] for w in unknown],
                "text": "카카오맵에서 이 동네에 매장이 있는지 먼저 찾아 주세요: " + ", ".join(unknown) + ". " + ASK_STORE}
    # 같은 일정에 같은 종류 쿠폰(카페 둘 등)을 몰지 않음(12-09 최종 QA: 시연 쿠폰 셋이 한 미팅 13:30에 몰림). 비는 일정 → 집·회사 → 잡힌 일정 순
    busy = set()
    if taken and step and step != "기타":
        busy = {c for c in cands if not c[3] and (c[0], c[1], step) in taken}
    for day, area, why, fallback, tm in [c for c in cands if c not in busy] + [c for c in cands if c in busy]:
        if _has_store(stores.get(f"{area} {brand}"), brand):
            left = _left(dday) if day == t else (
                "그날이 만료일이에요" if day == exp else f"오늘 기준 만료까지 {dday}일 남았어요")
            if fallback:
                full = any(_has_store(stores.get(f"{c[1]} {brand}"), brand) for c in busy)
                head = (f"만료 전 일정에는 다른 {step} 쿠폰을 먼저 잡아 두었어요. " if full
                        else f"만료 전 일정이 있는 동네에는 {brand} 매장이 없어요. " if any(not c[3] for c in cands)
                        else "만료 전 일정에 갈 동네가 없어요. ")
                text = head + (f"{why}인 {area}의 {brand}에서 오늘 쓰세요. 오늘이 만료일이에요" if exp == t
                               else f"{why}인 {area}의 {brand}에서 {md(exp, t)} 만료일까지 쓰세요")
                content = f"{area} {brand}에서 {(g.get('name') or '').strip() or '쿠폰'} 쓰기"   # 브랜드 두 번 막기(12-07)
            elif why.endswith(" 장소"):
                stem = area[:-1] if area.endswith(("역", "동")) and len(area) > 2 else area
                same = stem in why or any(len(w) >= 2 and area.startswith(w) for w in why.split())   # 「홍대 저녁」·홍대입구
                text = (f"{md(day, t)} {why[:-3]} 가는 길에 {brand}에서 쓰세요. {left}" if same
                        else f"{md(day, t)} {why[:-3]}에 가는 {area}의 {brand}에서 쓰세요. {left}")
                content = f"{area} 가는 길 {lab} 쓰기"
            else:  # 장소 없는 일정 날의 회사·집 동네
                text = f"{md(day, t)} {why}인 {area}의 {brand}에서 쓰세요. {left}"
                content = f"{area} 가는 길 {lab} 쓰기"
            task = {"content": content, "due": day.isoformat(), "place": area}
            if tm:   # 일정 30분 전 알림 일정(그 시각에 그 동네 매장에서 쓰도록, 휴대폰 캘린더 알림이 「지나갈 때 알림」을 대신함)
                h, m = map(int, tm.split(":"))
                st = h * 60 + m - 30
                if st >= 0:
                    task["time"] = f"{st // 60:02d}:{st % 60:02d}"
                    task["end"] = tm
                    text += f". {task['time']}에 맞춘 알림 일정을 만들 수 있어요"
            out = {**base, "plan": "쓰기", "rule": "짝짓기", "date": day.isoformat(), "area": area, "why": why, "time": tm,
                   "map_link": map_link(area, brand), "text": text, "task": task}
            card = _card_for(stores, f"{area} {brand}", brand)
            if card:
                out["store"] = card
                task["place"] = card["name"]
                task["link"] = card["route_link"]
                out["text"] = text + f". 찾은 매장: {_card_text(card)}"
            return out
    opens = max(t, exp - timedelta(days=30))   # 카카오 발행 교환권은 만료 30일 전부터 연장 신청(선물하기 안내, 12-04)
    text = f"만료 전 갈 동네에 {brand} 매장이 없어요. {md(exp, t)} 만료 전에 선물함에서 유효기간 연장을 요청하세요. "
    text += (f"이 쿠폰은 {EXCLUDED[ex]}이라 표준약관이 적용되지 않아 연장 조건은 발행사 약관을 따라요" if ex
             else "표준약관 기준으로 3개월 단위로 늘어나요")
    if opens > t:
        text += f". 카카오가 발행한 교환권은 {md(opens, t)}부터 연장 신청 버튼이 열려요"
    return {**base, "plan": "연장 요청", "rule": "K0" if ex else "K4", "extend_opens": opens.isoformat(), "text": text,
            "task": {"content": f"{lab} 유효기간 연장 요청(선물함)", "due": opens.isoformat()}}


def plan_all(gifts: list[dict], today: str, events: list[dict], home: str | None = None,
             work: str | None = None, stores: dict | None = None) -> dict:
    """만료가 가까운 순서로 모두 판정."""
    t = _d(today)
    order = sorted(gifts, key=lambda g: (_d(g["expires"], t), str(g.get("id"))))
    import life   # 종류(식사·카페·디저트·편의점)
    taken, rows = set(), []
    for g in order:
        st = life.step_of(g["brand"]) if (g.get("brand") or "").strip() else "기타"
        r = plan_gift(g, today, events, home, work, stores, taken=taken, step=st)
        if r.get("plan") == "쓰기" and st != "기타":
            taken.add((_d(r["date"]), r["area"], st))
        rows.append(r)
    search = list(dict.fromkeys(k for r in rows for k in r.get("search", [])))
    pairs = list({p[0]: p for r in rows for p in r.get("search_pairs", [])}.values())
    plan = sorted(((r["date"], r["area"], r["brand"], r["label"]) for r in rows if r.get("plan") == "쓰기"))
    schedule = [{"date": d, "weekday": WEEKDAYS[_d(d).weekday()], "area": a, "brand": b, "label": n} for d, a, b, n in plan]
    out = {"today": t.isoformat(), "rows": rows, "search_first": search, "source": SOURCE, "schedule": schedule,
           "footer": "연장·환불은 본인 확인이 필요해 선물함에서 직접 신청해요. 할 일은 확인을 받고 톡캘린더에 넣어 드려요."}
    if pairs:
        out["search_pairs"] = pairs
    if schedule:
        out["schedule_text"] = "이번 쓸 날: " + " / ".join(
            f"{md(_d(s['date']), t)}({s['weekday']}) {s['area']} {s['label']}" for s in schedule)
    return out


def plan_here(gifts: list[dict], today: str, here: str, stores: dict | None = None) -> dict:
    """「지금 ○○인데 쓸 쿠폰 있어?」 캘린더 없이 지금 동네에서 바로 쓸 쿠폰(만료 가까운 순).
    매장을 못 찾은 쿠폰, 앱 쿠폰, 만료된 쿠폰도 따로 알린다(12-04 QA: 빠진 쿠폰을 말하지 않아 에이전트가 따로 찾음)."""
    t = _d(today)
    stores = stores or {}
    order = sorted(gifts, key=lambda g: (_d(g["expires"], t), str(g.get("id"))))
    live = [g for g in order if _d(g["expires"], t) >= t]
    apps = [g for g in live if app_use(g)]
    shops = [g for g in live if not app_use(g) and (g.get("brand") or "").strip()]
    unknown = list(dict.fromkeys(f"{here} {g['brand'].strip()}" for g in shops
                                 if f"{here} {g['brand'].strip()}" not in stores))
    if unknown:
        pairs = list({f"{here} {g['brand'].strip()}": [f"{here} {g['brand'].strip()}", here, canonical(g["brand"])]
                      for g in shops if f"{here} {g['brand'].strip()}" in unknown}.values())
        return {"today": t.isoformat(), "here": here, "plan": "검색 필요", "search": unknown, "search_pairs": pairs,
                "text": "카카오맵에서 이 동네에 매장이 있는지 먼저 찾아 주세요: " + ", ".join(unknown) + ". " + ASK_STORE}

    def row(g):
        b, exp = (g.get("brand") or "").strip(), _d(g["expires"], t)
        r = {"id": g.get("id"), "name": g.get("name") or label(b, None), "brand": b, "label": label(b, g.get("name")),
             "expires": exp.isoformat(), "d_day": (exp - t).days}
        if g.get("balance") is not None:
            r["balance"] = int(g["balance"])
        return r

    use, none = [], []
    for g in shops:
        b = g["brand"].strip()
        r = row(g)
        if not _has_store(stores.get(f"{here} {b}"), b):
            none.append(r)
            continue
        r["map_link"] = map_link(here, b)
        card = _card_for(stores, f"{here} {b}", b)
        if card:
            r["store"] = card
        use.append(r)
    app_rows = [row(g) for g in apps]
    expired = [plan_gift(g, today, [], stores={}) for g in order if _d(g["expires"], t) < t]
    skipped = [g.get("name") for g in live if not app_use(g) and not (g.get("brand") or "").strip()]
    text = (f"지금 {here}에서 쓸 수 있는 쿠폰은 {len(use)}장이에요. " + ", ".join(f"{u['label']} {dd(u['d_day'])}" for u in use)
            if use else f"지금 {here}에서 쓸 수 있는 쿠폰이 없어요")
    seen, cards = set(), []
    for u in use:   # 같은 브랜드 쿠폰이 여러 장이면 매장은 한 번만
        if u.get("store") and u["brand"] not in seen:
            seen.add(u["brand"])
            cards.append(f"{u['brand']}{_jo(u['brand'], '은', '는')} {_card_text(u['store'])}")
    if cards:
        text += ". 찾은 매장: " + ", ".join(cards)
    money = [u for u in use if "balance" in u]
    if money:   # 금액권은 잔액 안에서 다른 메뉴로 올려 쓸 수 있다(제6조 ③)
        text += ". 금액권은 잔액 안에서 어떤 메뉴든 고르고 모자라면 차액만 더 내요: " + ", ".join(
            f"{u['label']} 잔액 {u['balance']:,}원" for u in money)
    if none:
        text += (". 이 동네에서 매장을 찾지 못한 쿠폰: " + ", ".join(f"{n['label']} {dd(n['d_day'])}" for n in none))
        if any(n["d_day"] <= 3 for n in none):
            text += ". 만료가 가까우면 다른 동네 매장을 찾거나 연장을 요청하세요"
    if app_rows:
        text += ". 앱에서 쓰는 쿠폰은 동네와 상관없이 쓸 수 있어요: " + ", ".join(
            f"{a['label']} {dd(a['d_day'])}" for a in app_rows)
    for r in expired:
        e = _d(r["expires"])
        rest = r["text"].split("지났어요. ", 1)[-1]
        text += f". {r['label']}{_jo(r['label'], '은', '는')} {md(e, t)}에 만료돼 여기서 쓸 수 없어요. {rest}"
    out = {"today": t.isoformat(), "here": here, "plan": "지금 여기", "use": use, "brand_unknown": skipped, "text": text}
    if none:
        out["not_here"] = none
    if app_rows:
        out["app"] = app_rows
    if expired:
        out["expired"] = expired
    return out

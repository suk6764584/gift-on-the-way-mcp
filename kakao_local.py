"""카카오 로컬 키워드 검색(선택). 환경 변수 KAKAO_REST_API_KEY 가 있으면 서버가 「<동네> <브랜드>」를 직접 찾는다.

키가 없거나 검색이 실패하면 아무것도 하지 않고 검색할 낱말을 돌려준다(에이전트가 사용자에게 묻거나 찾은 결과를 넣음).
12-04: 좌표·장소 주소·거리까지 받아 매장 지도 링크와 길찾기 링크, 근처 매장(nearby)을 만든다.
12-04 v1.2: 판정 도구(PlanGiftUse·GiftsUsableHere)도 동네 자리를 먼저 찾고 그 둘레 1km 를 가까운 순으로 찾는다(fill).
  같은 검색은 10분 동안 기억해 같은 질문에 같은 매장이 나오게 하고, 여러 동네는 동시에 찾는다. 한 번 기다리는 시간 3초.
12-04 QA: 동네 이름을 그대로 찾으면 「신촌」이 안산자락길, 「여의도」가 한강, 「을지로」가 더그랜드롯데로 잡혀 매장이 0곳이 됐다
  → 같은 이름의 지하철역(카테고리 SW8)을 먼저 찾고, 역 이름이 동네 이름과 맞을 때만 그 역을 자리로 쓴다(center).
에이전트가 검색어를 바꿔 넣어 결과가 흔들리는 일을 줄이려는 것(2026-12-02 패널 QA 지적).
API: GET https://dapi.kakao.com/v2/local/search/keyword.json?query=… , 머리 Authorization: KakaoAK <REST 키>
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TIMEOUT = 3.0
HERE_RADIUS = 1000     # 판정 도구가 「그 동네에 매장이 있다」로 보는 거리(m)
NEAR_RADIUS = 2000     # FindNearbyStores 반경(m)
_TTL = 600
_CACHE: dict = {}


def _url() -> str:
    return os.environ.get("KAKAO_LOCAL_URL", "https://dapi.kakao.com/v2/local/search/keyword.json")


def enabled() -> bool:
    return bool(os.environ.get("KAKAO_REST_API_KEY"))


def _doc(d: dict) -> dict:
    out = {"place_name": d.get("place_name", ""), "address_name": d.get("address_name", ""),
           "road_address_name": d.get("road_address_name", ""), "x": d.get("x", ""), "y": d.get("y", ""),
           "place_url": d.get("place_url", ""), "phone": d.get("phone", "")}
    if str(d.get("distance") or "").isdigit():
        out["distance"] = int(d["distance"])
    return out


def search(query: str, timeout: float = TIMEOUT, x: str | None = None, y: str | None = None,
           radius: int | None = None, sort: str | None = None, size: int = 15,
           category: str | None = None) -> list[dict] | None:
    """장소 목록(이름·주소·좌표·장소 주소, 중심을 주면 거리 m). 키가 없거나 실패하면 None. 성공한 결과는 10분 기억."""
    key = os.environ.get("KAKAO_REST_API_KEY")
    if not key:
        return None
    q = {"query": query, "size": size}
    if x and y:
        q.update(x=x, y=y)
    if radius:
        q["radius"] = radius
    if sort:
        q["sort"] = sort
    if category:
        q["category_group_code"] = category
    url = _url() + "?" + urllib.parse.urlencode(q)
    hit = _CACHE.get(url)
    if hit and time.time() - hit[0] < _TTL:
        return [dict(d) for d in hit[1]]
    req = urllib.request.Request(url, headers={"Authorization": f"KakaoAK {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            docs = [_doc(d) for d in json.loads(r.read().decode("utf-8")).get("documents", [])]
    except Exception:
        return None
    if len(_CACHE) > 500:
        _CACHE.clear()
    _CACHE[url] = (time.time(), docs)
    return [dict(d) for d in docs]


def _core(s: str) -> str:
    return re.sub(r"\s+", "", str(s))


def center(area: str) -> dict | None:
    """동네 이름의 자리. 같은 이름의 지하철역이 있으면 역(「신촌」 → 신촌역 2호선), 없으면 키워드 첫 결과.
    실패하면 None, 못 찾으면 빈 dict."""
    a = str(area).strip()
    core = _core(a)
    base = core[:-1] if core.endswith("역") else core
    st = search(a if a.endswith("역") else a + "역", size=3, category="SW8")
    if st is None:
        return None
    for d in st:
        stem = _core(d["place_name"].split()[0]) if d["place_name"] else ""
        stem = stem[:-1] if stem.endswith("역") else stem
        if stem and (stem == base or stem.startswith(base) or base.endswith(stem)
                     or (base.endswith("동") and stem == base[:-1])) and d["x"] and d["y"]:
            return d
    c = search(a, size=1)
    if c is None:
        return None
    return c[0] if c and c[0]["x"] and c[0]["y"] else {}


_STOP = {"미팅", "회의", "저녁", "점심", "아침", "약속", "모임", "수업", "생일", "시험", "데이트", "출장", "면접", "예약", "병원",
         "운동", "회식", "스터디", "test", "테스트", "일정", "할일", "친구", "가족", "엄마", "아빠", "동기", "팀", "같이",
         "중앙", "본사", "회사", "학교", "집", "센터", "학원"}
_TAIL = ("에서", "으로", "에", "로", "쪽", "근처", "앞", "역앞")


def title_area(title: str, max_try: int = 3) -> str | None:
    """일정 제목에 든 동네·역 이름(12-09: 톡캘린더 일정 응답에 장소가 없어 제목에서 찾음, 사용자 선택).
    같은 이름의 지하철역이 있을 때만 받는다(「강남역 미팅」 → 강남역, 「망원동 저녁」 → 망원동). 아무 낱말이나 키워드 첫 결과로 받지 않는다.
    키가 없으면 「~역」으로 끝나는 낱말만."""
    groups = []   # 낱말마다 [그대로, 조사 뗀 것]: 「을지로」는 그대로, 「홍대에서」는 「홍대」
    for w in re.findall(r"[가-힣A-Za-z0-9]+", str(title or "")):
        forms = [w]
        for tail in _TAIL:
            if w.endswith(tail) and len(w) - len(tail) >= 2:
                forms.append(w[: -len(tail)])
                break
        forms = [f for f in forms if len(f) >= 2 and f.lower() not in _STOP and not f.isdigit()]
        if forms and forms[-1].lower() not in _STOP:
            groups.append(forms)
    if not enabled():
        return next((f for fs in groups for f in fs if f.endswith("역") and len(f) >= 3), None)
    for forms in groups[:max_try]:
        for w in forms:
            base = w[:-1] if w.endswith("역") else w
            st = search(w if w.endswith("역") else w + "역", size=3, category="SW8")
            for d in st or []:
                stem = _core(d["place_name"].split()[0]) if d["place_name"] else ""
                stem = stem[:-1] if stem.endswith("역") else stem
                if stem and (stem == base or (len(base) >= 2 and stem.startswith(base))
                             or (base.endswith("동") and stem == base[:-1])):   # 「홍대」 → 홍대입구, 「을지로」 → 을지로입구
                    return w
    return None


def nearby(area: str, brand: str, radius: int = NEAR_RADIUS) -> dict | None:
    """동네 자리(center)를 중심으로 브랜드 매장을 가까운 순으로. 실패하면 None, 동네를 못 찾으면 center 가 빈 값."""
    c = center(area)
    if c is None:
        return None
    if not c:
        return {"center": "", "docs": []}
    docs = search(brand, x=c["x"], y=c["y"], radius=radius, sort="distance")
    if docs is None:
        return None
    return {"center": c["place_name"], "docs": docs}


def fill(pairs: list, stores: dict | None, radius: int = HERE_RADIUS) -> tuple[dict, list[str]]:
    """pairs: [낱말, 동네, 검색할 브랜드]. 동네 자리 둘레 radius 안을 가까운 순으로 찾아 stores[낱말] 에 넣는다.
    동네 자리를 못 찾으면 「<동네> <브랜드>」 키워드 검색으로 넘어간다. 돌려주는 둘째 값은 찾지 못한(실패한) 낱말."""
    out, failed = dict(stores or {}), []

    def one(p):
        word, area, brand = p[0], p[1], p[2]
        r = nearby(area, brand, radius)
        if r is None:
            return word, None
        if not r["center"]:
            return word, search(word)
        return word, r["docs"]

    if pairs:
        with ThreadPoolExecutor(max_workers=min(4, len(pairs))) as ex:
            for word, res in ex.map(one, pairs):
                if res is None:
                    failed.append(word)
                else:
                    out[word] = res
    return out, failed

"""카카오 로컬 키워드 검색(선택). 환경 변수 KAKAO_REST_API_KEY 가 있으면 서버가 「<동네> <브랜드>」를 직접 찾는다.

키가 없거나 검색이 실패하면 아무것도 하지 않고 검색할 낱말을 돌려준다(에이전트가 사용자에게 묻거나 찾은 결과를 넣음).
12-04: 좌표·장소 주소·거리까지 받아 매장 지도 링크와 길찾기 링크, 근처 매장(nearby)을 만든다.
에이전트가 검색어를 바꿔 넣어 결과가 흔들리는 일을 줄이려는 것(2026-12-02 패널 QA 지적).
API: GET https://dapi.kakao.com/v2/local/search/keyword.json?query=… , 머리 Authorization: KakaoAK <REST 키>
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request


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


def search(query: str, timeout: float = 5.0, x: str | None = None, y: str | None = None,
           radius: int | None = None, sort: str | None = None, size: int = 15) -> list[dict] | None:
    """장소 목록(이름·주소·좌표·장소 주소, 중심을 주면 거리 m). 키가 없거나 실패하면 None."""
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
    req = urllib.request.Request(_url() + "?" + urllib.parse.urlencode(q), headers={"Authorization": f"KakaoAK {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            docs = json.loads(r.read().decode("utf-8")).get("documents", [])
    except Exception:
        return None
    return [_doc(d) for d in docs]


def nearby(area: str, brand: str, radius: int = 2000) -> dict | None:
    """동네 이름을 먼저 찾아 그 자리를 중심으로 브랜드 매장을 가까운 순으로. 실패하면 None, 동네를 못 찾으면 center 가 빈 값."""
    c = search(area, size=1)
    if c is None:
        return None
    if not c or not (c[0]["x"] and c[0]["y"]):
        return {"center": "", "docs": []}
    docs = search(brand, x=c[0]["x"], y=c[0]["y"], radius=radius, sort="distance")
    if docs is None:
        return None
    return {"center": c[0]["place_name"], "docs": docs}


def fill(words: list[str], stores: dict | None) -> tuple[dict, list[str]]:
    """검색할 낱말을 직접 찾아 stores 에 더한다. 돌려주는 둘째 값은 찾지 못한(실패한) 낱말."""
    out, failed = dict(stores or {}), []
    for w in words:
        res = search(w)
        if res is None:
            failed.append(w)
        else:
            out[w] = res
    return out, failed

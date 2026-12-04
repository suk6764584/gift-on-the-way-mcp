"""카카오 로컬 키워드 검색(선택). 환경 변수 KAKAO_REST_API_KEY 가 있으면 서버가 「<동네> <브랜드>」를 직접 찾는다.

키가 없거나 검색이 실패하면 아무것도 하지 않고, 에이전트가 카카오맵 MCP 로 찾아 stores 에 넣는 두 단계 흐름으로 돌아간다.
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


def search(query: str, timeout: float = 5.0) -> list[dict] | None:
    """장소 이름·주소 목록(최대 15곳). 키가 없거나 실패하면 None."""
    key = os.environ.get("KAKAO_REST_API_KEY")
    if not key:
        return None
    req = urllib.request.Request(_url() + "?" + urllib.parse.urlencode({"query": query, "size": 15}),
                                 headers={"Authorization": f"KakaoAK {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            docs = json.loads(r.read().decode("utf-8")).get("documents", [])
    except Exception:
        return None
    return [{"place_name": d.get("place_name", ""), "address_name": d.get("address_name", "")} for d in docs]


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

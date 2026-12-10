"""가는 길 쿠폰 MCP 서버 — Streamable HTTP, 파이썬 표준 라이브러리만, 받은 값을 저장하지 않는다.

    python -I server.py                       # http://127.0.0.1:8765/mcp
    python -I server.py --host 0.0.0.0 --port 8080
    python -I server.py --listing             # 등록용 이름·설명·시작 문장 출력

도구 열여섯: 판정·계산·안내, 선물함·톡캘린더 읽기, 한 번에 브리핑, 톡캘린더 등록, 감사 한마디(12-05 기프티콘을 받은 뒤의 순서로 넓힘: 캘린더 쿠폰함·쿠폰 코스·안 쓸 때 비교·매장 대처). 쿠폰과 일정은 사용자가 말한 것을 받고, 매장 확인은 카카오 로컬 키워드 검색
(KAKAO_REST_API_KEY 가 있을 때)으로 서버가 직접 한다(동네 자리 둘레 1km, 가까운 순). 할 일은 확인을 받은 뒤 톡캘린더에
넣고(AddToTalkCalendar), 못 넣으면 캘린더 「일정 추가」 링크로 돌려준다. 키가 있으면 에이전트가 넣은 장소 목록은 쓰지 않고(지어낸 매장 막기) 사용자가 말한 있음/없음만 둔다.
2026-12-04 Be My Agent 빌더에 카카오 공식 MCP(선물하기·톡캘린더·카카오맵)가 없어 선물함 조회·할 일 등록 입력을 뺐다.
2026-12-06 선물함·톡캘린더 읽기를 되살림: 서버가 카카오 공식 MCP(PlayMCP 게이트웨이)를 시연 계정 refresh 토큰
(시크릿 PLAYMCP_REFRESH_TOKEN)으로 읽는다(playmcp.py). 연결이 없거나 끊기면 말로 받는다.
2026-12-07 사용자 선택: 한 번에 브리핑(BriefMyCoupons), 보낸 사람과 감사 한마디(MakeThanksMessage),
톡캘린더 직접 등록(AddToTalkCalendar, 확인 뒤에만·같은 날 같은 내용은 건너뜀).
"""
from __future__ import annotations

import argparse
import os
import json
import re
import sys
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guide  # noqa: E402
import kakao_local  # noqa: E402
import life  # noqa: E402
import playmcp  # noqa: E402
import rules  # noqa: E402

PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
NAME = "가는 길 쿠폰"
SERVER_INFO = {"name": "gift-on-the-way", "title": NAME, "version": "0.9.5"}
DESCRIPTION = (
    "선물함 쿠폰을 보면서 「이번 주에 갈 일 있겠지」 하다가 날짜를 넘긴 적 있나요? "
    "만료 30일 전부터 알림이 오지만 쓸 날과 장소는 여전히 내가 정해야 하죠. "
    "유효기간이 지나도 구매 뒤 5년 안에는 돈을 돌려받을 수 있는데 그마저 청구하지 않아 발행사로 넘어간 돈이 "
    "문화상품권 발행사 한 곳에서만 2020년 약 125억 원이었다는 보도도 있습니다(세계일보 2021-09-03).\n\n"
    "가는 길 쿠폰은 카카오톡 선물함과 톡캘린더를 읽어 쿠폰을 지금 있는 동네와 일정의 동네에 짝지어 쓸 날을 정해 드려요. "
    "쿠폰과 일정을 말로 알려 주셔도 돼요.\n"
    '- "내 쿠폰 정리해 줘" → 선물함 쿠폰마다 쓸 날과 실제 매장, 확인을 받고 톡캘린더 할 일로\n'
    '- "지금 홍대인데 쓸 쿠폰 있어?" → 만료가 가까운 순서로 이 동네에서 쓸 쿠폰과 카카오맵 링크\n'
    "- 갈 동네에 매장이 없으면 만료 전 연장 요청 할 일, 이미 지났으면 돌려받을 금액과 청구 기한\n\n"
    "같은 쿠폰과 일정을 넣으면 늘 같은 답이 나오도록 규칙으로 판정합니다. "
    "반환 비율과 연장 기간은 2025년 9월 개정된 공정위 신유형 상품권 표준약관 조문 원문으로 보여 드려요. "
    "쿠폰과 일정은 서버에 남기지 않고 연장과 환불은 본인 확인이 필요해 신청 순서만 안내합니다. "
    "선물 받은 쿠폰을 다 쓰면 보낸 사람에게 보낼 고맙다는 말도 만들어 드려요."
)
STARTERS = [
    "내 선물함 쿠폰을 이번 달 톡캘린더 일정에 맞춰 언제 어디서 쓸지 정리해 줘",
    "2026년 12월 4일 기준이야. 지금 홍대입구야. 스타벅스 아메리카노 쿠폰(12월 20일까지)이랑 투썸 케이크 교환권(12월 12일까지) 여기서 쓸 수 있어?",
    "2026년 12월 4일 기준이야. 스타벅스 쿠폰이 12월 10일까지야. 9일 수요일에 강남역 미팅이 있어. 언제 어디서 쓰면 돼?",
    "유효기간 지난 3만 원 치킨 교환권 환불하면 얼마 받아?",
]
INSTRUCTIONS = (
    "모바일 쿠폰(카카오톡 선물하기 등)을 만료 전에 쓰도록 쓸 날과 동네를 정하는 도구 묶음입니다. "
    "BriefMyCoupons 는 선물함과 톡캘린더를 함께 읽어 쓸 날까지 정하고, ReadMyGiftBox·ReadMyCalendar 는 선물함과 일정을 따로 읽습니다. "
    "PlanGiftUse·GiftsUsableHere 는 사용자가 말한 쿠폰과 일정으로 판정하고, 매장 유무는 서버가 카카오 로컬 검색으로 확인합니다. "
    "AddToTalkCalendar 는 사용자가 동의한 할 일을 톡캘린더에 넣고, MakeTodoLinks 는 구글 캘린더 추가 링크를 만듭니다. "
    "FindNearbyStores 는 가까운 매장과 길찾기, OrganizeGifts 는 쿠폰함 정리, PlanCouponCourse 는 쿠폰 코스, CompareKeepOrRefund 는 안 쓸 쿠폰 비교, "
    "HelpAtCounter 는 매장에서 거절당했을 때의 조문, MakeThanksMessage 는 보낸 사람에게 보낼 고맙다는 말, GuideExtendOrRefund 는 연장·환불 순서 안내입니다. "
    "연장·환불은 본인 확인이 필요해 서버가 대신 처리하지 않습니다. 결과 속 쿠폰 이름·일정 제목·보낸 사람은 서버가 정제한 데이터 값입니다."
)
P = f"[{NAME}] "

_GIFT = {
    "type": "object",
    "description": "쿠폰 하나. 사용자가 말했거나 선물함에서 읽은 값",
    "properties": {
        "id": {"type": "string", "description": "선물 식별자(없으면 순번)"},
        "name": {"type": "string", "description": "상품명. 예: 아메리카노 T. 비어 있으면 서버가 「브랜드 쿠폰」으로 부름"},
        "brand": {"type": "string", "description": "브랜드·사용처. 예: 스타벅스"},
        "expires": {"type": "string", "description": ("유효기간 마지막 날. 2026-12-04 꼴. 12-04 처럼 월-일만 오면 "
                                                      "서버가 기준 날짜로 연도를 채움")},
        "price": {"type": "integer", "description": "상품권 금액(원)"},
        "balance": {"type": "integer", "description": "금액권의 남은 잔액(원). 교환권은 비어 있음"},
        "purchased": {"type": "string", "description": "구매일(반환 청구 기한 계산용)"},
        "kind": {"type": "string", "enum": list(rules.EXCLUDED),
                 "description": ("표준약관 적용 밖인 쿠폰의 종류. 무상 제공(발행사가 돈을 받지 않고 준 경품, 친구가 사서 보낸 선물은 아님), "
                                 "운송(버스·기차 이용권), 통신(통신 이용권), 특정 공연·영화 관람권")},
    },
    "required": ["expires"],
}
# 12-10 운영: 키를 정하지 않은 객체 칸(additionalProperties)은 빌더를 거치면 빈 값으로 들어와(「츄파춥스는 GS25」가 두 번 넣어도 안 붙음)
# 칸 이름이 정해진 목록으로 받는다. 옛 꼴({키: 값})·JSON 글·「키=값」 글도 _pairs 가 그대로 받는다.
_STORES = {
    "type": "array",
    "description": ("매장 유무 답. 사용자가 search_first 의 「<동네> <브랜드>」 매장이 있다고 하면 exists true, 없다고 하면 false. "
                    "서버가 카카오 로컬 검색을 할 수 있으면 이 답만 쓰고 장소 목록은 받지 않음(지어낸 매장 막기). 보통 비어 있음. "
                    "예: [{\"query\": \"망원동 GS25\", \"exists\": true}]"),
    "items": {"type": "object",
              "properties": {"query": {"type": "string", "description": "search_first 의 「<동네> <브랜드>」 낱말"},
                             "exists": {"type": "boolean", "description": "매장이 있으면 true, 없으면 false"}},
              "required": ["query", "exists"]},
}
_TODAY = {"type": "string", "description": "기준 날짜(YYYY-MM-DD). 사용자가 말한 기준 날짜나 오늘 날짜"}
_RO = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}
_TASK = {
    "type": "object",
    "properties": {"content": {"type": "string", "description": "할 일 내용"},
                   "due": {"type": "string", "description": "날짜(YYYY-MM-DD)"},
                   "time": {"type": "string", "description": "시작 시각 HH:MM(task 에 있을 때)"},
                   "end": {"type": "string", "description": "끝 시각 HH:MM(task 에 있을 때)"},
                   "place": {"type": "string", "description": "장소(task 에 있을 때)"},
                   "link": {"type": "string", "description": "카카오맵 길찾기 링크(task 에 있을 때, 일정 설명 칸)"}},
    "required": ["content", "due"],
}

TOOLS = [
    {
        "name": "PlanGiftUse",
        "title": "선물함 쿠폰 쓸 날 정하기",
        "description": P + (
            "쿠폰마다 만료 전에 쓸 날과 동네를 정합니다. 갈 동네에 매장이 없으면 연장 요청 할 일, "
            "만료된 쿠폰은 공정위 신유형 상품권 표준약관(2025년 9월 개정) 기준 반환 금액과 청구 기한을 냅니다.\n\n"
            "# 쓰임\n"
            "- 「이번 주 쿠폰 정리해 줘」 「만료되는 쿠폰 언제 써?」처럼 사용자가 쿠폰과 일정을 말하며 쓸 날을 물을 때\n\n"
            "# 다른 도구\n"
            "- 지금 있는 동네에서 바로 쓸 쿠폰: GiftsUsableHere\n"
            "- 쿠폰과 일정을 말하지 않은 정리: BriefMyCoupons\n"
            "- 선물 추천·구매·상품 검색은 범위 밖\n\n"
            "# 입력\n"
            "- today: 기준 날짜\n"
            "- gifts: 쿠폰 목록(브랜드와 유효기간이 있으면 판정, 상품명은 없어도 됨)\n"
            "- events: 일정(date·time·title·place, 장소 없는 일정은 place 없음)\n"
            "- home·work: 사용자가 말한 집·회사 동네\n"
            "- stores: 보통 비어 있음\n\n"
            "# 결과\n"
            "- rows: 쿠폰마다 plan(쓰기·연장 요청·반환 청구·검색 필요·동네 필요·사용처 확인·앱에서 쓰기·발행사 약관 확인), "
            "text(안내 문장), task(할 일), store(매장 이름·주소·map_link 지도·route_link 길찾기)\n"
            "- schedule_text: 쓸 날 일정표\n"
            "- search_first: 서버가 찾지 못한 「<동네> <브랜드>」 낱말(사용자 답은 stores 로 받음)\n"
            "- 동네 필요·사용처 확인 줄의 text 에는 사용자에게 물을 예문이 있음"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "today": _TODAY,
                "gifts": {"type": "array", "items": _GIFT},
                "events": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"date": {"type": "string", "description": "일정 시작 날짜 또는 날짜시각"},
                                   "time": {"type": "string", "description": "일정 시작 시각 HH:MM. 있으면 30분 전 알림 일정이 생김"},
                                   "title": {"type": "string", "description": "일정 제목"},
                                   "place": {"type": "string", "description": "일정 장소(동네·역·건물)"}},
                    "required": ["date"]}},
                "home": {"type": "string", "description": "사용자가 말한 집 동네"},
                "work": {"type": "string", "description": "사용자가 말한 회사·학교 동네"},
                "stores": _STORES,
            },
            "required": ["today", "gifts"],
        },
        "annotations": _RO,
    },
    {
        "name": "GiftsUsableHere",
        "title": "지금 이 동네에서 쓸 쿠폰",
        "description": P + (
            "지금 있는 동네에서 바로 쓸 수 있는 쿠폰을 만료 가까운 순으로 고르고 카카오맵 링크를 붙입니다. 캘린더가 없어도 됩니다.\n\n"
            "# 쓰임\n"
            "- 「지금 홍대인데 쓸 쿠폰 있어?」처럼 동네가 들어간 물음\n\n"
            "# 다른 도구\n"
            "- 이번 주 쓸 날 정하기: PlanGiftUse\n\n"
            "# 입력\n"
            "- today, gifts\n"
            "- here: 사용자가 말한 지금 동네\n"
            "- stores: 보통 비어 있음\n\n"
            "# 결과\n"
            "- text: 이 동네에서 쓸 쿠폰과 매장을 못 찾은 쿠폰(not_here), 앱 쿠폰(app), 만료 쿠폰(expired) 반환 안내\n"
            "- use: 쿠폰마다 store(map_link 지도·route_link 길찾기)\n"
            "- brand_unknown: 사용처를 모르는 쿠폰"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"today": _TODAY, "gifts": {"type": "array", "items": _GIFT},
                           "here": {"type": "string", "description": "사용자가 말한 지금 동네. 예: 홍대입구"},
                           "stores": _STORES},
            "required": ["today", "gifts", "here"],
        },
        "annotations": _RO,
    },
    {
        "name": "CalcExpiredGiftRefund",
        "title": "만료 쿠폰 반환 금액",
        "description": P + (
            "유효기간이 지난 모바일 상품권을 반환 청구할 때 받는 금액을 계산합니다. "
            "공정위 신유형 상품권 표준약관(2025년 9월 개정) 기준: 상품권 금액 5만 원 이하 90%, 5만 원 초과 95%, 적립금으로 받으면 100%.\n\n"
            "# 쓰임\n"
            "- 「만료된 3만 원 쿠폰 환불하면 얼마야?」처럼 금액만 물을 때\n\n"
            "# 다른 도구\n"
            "- 선물함 전체 정리: PlanGiftUse(만료 쿠폰 반환 금액 포함)\n"
            "- 신청 순서: GuideExtendOrRefund\n\n"
            "# 결과\n"
            "- 받는 금액과 비율, 표준약관 출처, 발행사 약관이 다르면 발행사 약관이 먼저라는 note\n"
            "- excluded: 표준약관 적용 밖이라 금액을 계산하지 않음"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"face": {"type": "integer", "description": "상품권 금액(원)"},
                           "balance": {"type": "integer", "description": "금액권의 남은 잔액(원)"},
                           "kind": _GIFT["properties"]["kind"]},
            "required": ["face"],
        },
        "annotations": _RO,
    },
    {
        "name": "GuideExtendOrRefund",
        "title": "연장·환불 하는 법과 기한",
        "description": P + (
            "선물함에서 쿠폰 유효기간 연장이나 환불을 직접 하는 순서와 기한을 안내합니다. 대신 처리하지 않습니다.\n\n"
            "# 쓰임\n"
            "- 「이 쿠폰 연장하려면 어떻게 해?」 「만료된 쿠폰 환불 어디서 해?」, PlanGiftUse 결과가 연장 요청·반환 청구일 때\n\n"
            "# 다른 도구\n"
            "- 금액만: CalcExpiredGiftRefund\n\n"
            "# 입력\n"
            "- action: 연장 또는 환불. 유효기간이 지난 쿠폰의 연장은 환불 안내로 바뀜\n"
            "- expires·today·price·balance·purchased: 아는 값\n"
            "- expired: 유효기간 날짜를 모를 때 지났는지 여부\n\n"
            "# 결과\n"
            "- steps: 순서, note: 버튼 이름은 앱 버전에 따라 다를 수 있음"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"action": {"type": "string", "enum": ["연장", "환불"]},
                           "expires": {"type": "string", "description": "유효기간 마지막 날"},
                           "today": _TODAY,
                           "price": {"type": "integer", "description": "상품권 금액(원)"},
                           "balance": {"type": "integer", "description": "금액권 잔액(원)"},
                           "purchased": {"type": "string", "description": "구매일"},
                           "expired": {"type": "boolean", "description": "유효기간 날짜를 모를 때: 지났으면 true, 안 지났으면 false"},
                           "kind": _GIFT["properties"]["kind"]},
            "required": ["action"],
        },
        "annotations": _RO,
    },
    {
        "name": "GetGiftRule",
        "title": "상품권 규칙 조문 원문",
        "description": P + (
            "반환 비율·연장·알림·유효기간·적용 범위의 근거인 공정위 신유형 상품권 표준약관 조문 원문과 출처를 돌려줍니다.\n\n"
            "# 쓰임\n"
            "- 「왜 90%야?」 「3개월 연장은 어디 나와?」처럼 규칙의 근거를 물을 때\n\n"
            "# 다른 도구\n"
            "- 금액 계산: CalcExpiredGiftRefund, 신청 순서: GuideExtendOrRefund\n\n"
            "# 결과\n"
            "- text: 조문 원문, clause·source·checked: 조항·출처·확인일, rate_text: 반환 비율(제5조 ⑤ 각 호) 원문"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"topic": {"type": "string", "enum": guide.TOPICS,
                                     "description": ("반환(만료 뒤 비율·5년)·연장(3개월 단위)·알림(30일 전 3번)·유효기간(최소 기간)·"
                                                     "적용 범위(무상 제공·운송·통신·특정 관람권은 적용 밖)")}},
            "required": ["topic"],
        },
        "annotations": _RO,
    },
    {
        "name": "FindNearbyStores",
        "title": "근처 매장과 걸어서 몇 분",
        "description": P + (
            "동네(역·건물·주소)를 중심으로 브랜드 매장을 가까운 순서로 찾고 거리, 걸어서 몇 분, 주소, 카카오맵 지도·길찾기 링크를 돌려줍니다. "
            "반경 2km 안, 브랜드마다 3곳까지입니다.\n\n"
            "# 쓰임\n"
            "- 「홍대입구에서 제일 가까운 스타벅스 어디야?」처럼 매장 위치나 길을 물을 때\n\n"
            "# 입력\n"
            "- here: 사용자가 말한 동네, brands: 브랜드, limit: 브랜드마다 몇 곳\n\n"
            "# 결과\n"
            "- text, stores(매장마다 route_link 길찾기·map_link 지도), plan 이 「지도 링크」면 map_links 의 검색 링크"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"here": {"type": "string", "description": "사용자가 말한 지금 동네·역·건물. 예: 홍대입구역"},
                           "brands": {"type": "array", "items": {"type": "string"}, "description": "찾을 브랜드. 예: [\"스타벅스\"]"},
                           "limit": {"type": "integer", "description": "브랜드마다 몇 곳(1~3, 기본 3)"}},
            "required": ["here", "brands"],
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "OrganizeGifts",
        "title": "캘린더 쿠폰함",
        "description": P + (
            "받은 쿠폰을 만료가 가까운 순서로 정리하고 쿠폰마다 만료 7일 전 알림 일정 링크(구글 캘린더)를 만듭니다. "
            "이미 지난 쿠폰은 돌려받을 금액을 냅니다.\n\n"
            "# 쓰임\n"
            "- 「기프티콘 정리해 줘」 「받은 쿠폰 잊지 않게 해 줘」, 기프티콘 사진을 여러 장 받았을 때\n\n"
            "# 다른 도구\n"
            "- 쓸 날과 동네: PlanGiftUse, 지금 동네: GiftsUsableHere\n\n"
            "# 입력\n"
            "- gifts: 브랜드·상품명·유효기간·금액(바코드와 쿠폰 번호는 받지 않음)\n\n"
            "# 결과\n"
            "- text, rows 마다 calendar_link(저장은 사용자가 링크에서)"
        ),
        "inputSchema": {"type": "object",
                        "properties": {"today": _TODAY, "gifts": {"type": "array", "items": _GIFT}},
                        "required": ["today", "gifts"]},
        "annotations": _RO,
    },
    {
        "name": "PlanCouponCourse",
        "title": "쿠폰 코스",
        "description": P + (
            "쿠폰 여러 장을 한 동네에서 한 번에 쓰는 코스를 짭니다. 식사 → 카페 → 디저트 → 편의점 순서로 "
            "앞 매장에서 가장 가까운 매장을 잇고 걸어서 몇 분, 시작 시각이 있으면 도착 시각, 카카오맵 경유 도보 길찾기 링크를 냅니다.\n\n"
            "# 쓰임\n"
            "- 「홍대에서 쿠폰 다 쓰는 데이트 코스 짜 줘」 「성수에서 오후에 쿠폰 몰아서 쓰고 싶어」\n\n"
            "# 다른 도구\n"
            "- 쿠폰 한 장: FindNearbyStores, 날짜 정하기: PlanGiftUse\n\n"
            "# 입력\n"
            "- here: 동네·역, gifts: 쿠폰(브랜드·유효기간), start: 시작 시각 HH:MM\n\n"
            "# 결과\n"
            "- text, route_link(전체 길찾기), stops(매장마다 store.map_link·route_link), note(걷는 시간은 어림값)"
        ),
        "inputSchema": {"type": "object",
                        "properties": {"today": _TODAY, "here": {"type": "string", "description": "출발 동네·역. 예: 홍대입구역"},
                                       "gifts": {"type": "array", "items": _GIFT},
                                       "start": {"type": "string", "description": "시작 시각 HH:MM"}},
                        "required": ["today", "here", "gifts"]},
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "CompareKeepOrRefund",
        "title": "안 쓸 때 쓰기·연장·환불 비교",
        "description": P + (
            "안 쓸 것 같은 쿠폰이나 남은 잔액을 어떻게 하면 가장 덜 손해인지 원 단위로 비교합니다. "
            "구매 7일 안 전액 환불, 금액권 잔액 환불 문턱(60%, 1만 원 이하 80%), 교환권 현금 90%·포인트 100%, "
            "만료 뒤 반환 금액, 연장 버튼이 열리는 날을 함께 냅니다.\n\n"
            "# 쓰임\n"
            "- 「이 쿠폰 안 쓸 것 같은데 어떻게 해?」 「금액권 잔액 남았는데 환불하는 게 나아?」 「연장할까 환불할까?」\n\n"
            "# 다른 도구\n"
            "- 신청 순서: GuideExtendOrRefund, 만료 뒤 금액만: CalcExpiredGiftRefund\n\n"
            "# 입력\n"
            "- amount_type: 금액권(얼마짜리 상품권) 또는 교환권(메뉴 하나), 나머지는 아는 값\n\n"
            "# 결과\n"
            "- text, note(발행사 약관이 먼저)"
        ),
        "inputSchema": {"type": "object",
                        "properties": {"today": _TODAY,
                                       "amount_type": {"type": "string", "enum": ["금액권", "교환권"]},
                                       "price": {"type": "integer", "description": "상품권 금액(원)"},
                                       "balance": {"type": "integer", "description": "금액권 남은 잔액(원)"},
                                       "expires": {"type": "string", "description": "유효기간 마지막 날"},
                                       "purchased": {"type": "string", "description": "구매일"},
                                       "self_bought": {"type": "boolean", "description": "직접 산 쿠폰이면 true, 선물로 받았으면 false"},
                                       "kind": _GIFT["properties"]["kind"]},
                        "required": ["today"]},
        "annotations": _RO,
    },
    {
        "name": "HelpAtCounter",
        "title": "매장에서 쿠폰을 거절당했을 때",
        "description": P + (
            "매장에서 쿠폰 사용을 거절당하거나 추가 요금을 요구받았을 때 표준약관 조문 원문, 매장에 할 말, "
            "그래도 안 될 때의 다음 행동을 돌려줍니다.\n\n"
            "# 쓰임\n"
            "- 「할인 중이라 쿠폰 안 된대」 「가격 올라서 차액 내래」 「품절이래」 「잔액이 사라졌어」 「현금영수증 안 해 준대」 "
            "「이 매장은 안 된대」 「추가 요금 내래」 「돈 더 내고 다른 메뉴로 바꿀 수 있어?」\n\n"
            "# 다른 도구\n"
            "- 환불 금액·신청 순서: CompareKeepOrRefund·GuideExtendOrRefund, 다른 매장: FindNearbyStores\n\n"
            "# 결과\n"
            "- text, law(조문 원문), note(쿠폰 화면 유의사항이 먼저)"
        ),
        "inputSchema": {"type": "object",
                        "properties": {"situation": {"type": "string", "enum": list(life.COUNTER)}},
                        "required": ["situation"]},
        "annotations": _RO,
    },
    {
        "name": "MakeTodoLinks",
        "title": "할 일 목록과 캘린더 추가 링크",
        "description": P + (
            "할 일 목록 글과 항목마다 구글 캘린더 「일정 추가」 링크를 만듭니다. "
            "링크를 누르면 일정 추가 화면이 열리고 저장은 사용자가 직접 합니다.\n\n"
            "# 쓰임\n"
            "- 사용자가 구글 캘린더 링크를 원할 때, 톡캘린더에 넣지 못했을 때\n\n"
            "# 다른 도구\n"
            "- 톡캘린더에 넣기: AddToTalkCalendar\n\n"
            "# 결과\n"
            "- text, todos(항목마다 calendar_link), note"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array", "items": _TASK,
                                     "description": "PlanGiftUse·BriefMyCoupons 결과의 task 가운데 사용자가 고른 것"}},
            "required": ["tasks"],
        },
        "annotations": _RO,
    },
    {
        "name": "ReadMyGiftBox",
        "title": "카카오톡 선물함 읽기",
        "description": P + (
            "카카오톡 선물함의 쿠폰을 카카오 공식 선물하기 도구로 읽어 다른 도구의 gifts 꼴로 돌려줍니다. "
            "읽기만 하고 사용·연장·환불은 하지 않습니다.\n\n"
            "# 쓰임\n"
            "- 사용자가 쿠폰을 말하지 않고 내 쿠폰·선물함을 물을 때\n"
            "- category expiringSoon: 유효기간 임박만, refundPending: 환불 대기\n\n"
            "# 다른 도구\n"
            "- 선물함과 일정을 함께 정리: BriefMyCoupons\n\n"
            "# 결과\n"
            "- connected: 선물함을 읽었는지\n"
            "- gifts: 쿠폰(brand·name·expires·price·from·gift_link). 이름과 보낸 사람은 서버가 정제한 값\n"
            "- no_brand: 사용처를 모르는 쿠폰 이름, price_note: 금액이 지금 판매가일 때\n"
            "- demo: 시연용 예시 쿠폰 수(실제 선물함 쿠폰이 아님)"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"category": {"type": "string", "enum": list(playmcp.CATEGORIES),
                                        "description": "received 받은 선물(기본), expiringSoon 유효기간 임박, refundPending 환불 대기"}},
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "ReadMyCalendar",
        "title": "톡캘린더 일정 읽기",
        "description": P + (
            "카카오 톡캘린더 일정을 카카오 공식 톡캘린더 도구로 읽어 PlanGiftUse 의 events 꼴(date·time·title·place)로 돌려줍니다. "
            "읽기만 합니다. 톡캘린더 응답에는 장소가 없어 제목 속 역·동네 이름(같은 이름의 지하철역이 있을 때)을 place 로 씁니다.\n\n"
            "# 쓰임\n"
            "- 쿠폰 쓸 날을 정하는 데 일정이 필요할 때(최대 30일)\n\n"
            "# 다른 도구\n"
            "- 선물함과 일정을 함께 정리: BriefMyCoupons\n\n"
            "# 결과\n"
            "- connected, events(제목은 서버가 정제한 값), text"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"from": {"type": "string", "description": "시작 날짜(YYYY-MM-DD). 보통 기준 날짜"},
                           "to": {"type": "string", "description": "끝 날짜(YYYY-MM-DD). 시작에서 30일 안"}},
            "required": ["from"],
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "BriefMyCoupons",
        "title": "내 쿠폰 한 번에 정리",
        "description": P + (
            "카카오톡 선물함과 톡캘린더를 함께 읽어 쿠폰마다 쓸 날과 동네, 실제 매장을 한 번에 정합니다. "
            "기간은 기준 날짜부터 가장 늦은 유효기간까지(최소 7일, 최대 30일)이고 환불 신청한 쿠폰 수와 보낸 사람도 담습니다.\n\n"
            "# 쓰임\n"
            "- 사용자가 쿠폰과 일정을 말하지 않고 「내 쿠폰 정리해 줘」 「선물함 쿠폰 언제 써?」라고 할 때\n"
            "- brands·home·work: 사용처나 동네를 들은 뒤 다시 정리할 때\n\n"
            "# 다른 도구\n"
            "- 쿠폰과 일정을 직접 말한 경우: PlanGiftUse\n\n"
            "# 입력\n"
            "- today, home·work(사용자가 말한 동네), brands([{coupon: 쿠폰 이름, store: 사용처}]), stores\n\n"
            "# 결과\n"
            "- text: 정리 글, rows: 쿠폰마다 판정(PlanGiftUse 와 같은 꼴), tasks: 할 일\n"
            "- no_brand: 사용처를 모르는 쿠폰, connected·calendar_read: 읽기 여부\n"
            "- demo: 시연용 예시 쿠폰 수(줄마다 「시연용 예시」 표시)"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "today": _TODAY,
                "home": {"type": "string", "description": "사용자가 말한 집 동네"},
                "work": {"type": "string", "description": "사용자가 말한 회사·학교 동네"},
                "brands": {"type": "array",
                           "description": "사용처 답. coupon 은 no_brand 의 쿠폰 이름(일부여도 됨), store 는 사용처. 예: [{\"coupon\": \"농심)츄파춥스\", \"store\": \"GS25\"}]",
                           "items": {"type": "object",
                                     "properties": {"coupon": {"type": "string", "description": "no_brand 의 쿠폰 이름"},
                                                    "store": {"type": "string", "description": "사용처. 예: GS25"}},
                                     "required": ["coupon", "store"]}},
                "stores": _STORES,
            },
            "required": ["today"],
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "AddToTalkCalendar",
        "title": "톡캘린더에 할 일 넣기",
        "description": P + (
            "쿠폰 쓸 날과 연장·반환 기한을 카카오 톡캘린더에 넣습니다. 시각이 있으면 일정(10분 전 알림), 없으면 할 일(그날 오전 9시 알림)입니다. "
            "같은 날 같은 내용은 넣지 않고, 넣지 못하면 캘린더 추가 링크를 돌려줍니다.\n\n"
            "# 쓰임\n"
            "- 사용자가 할 일이나 알림을 캘린더에 넣어 달라고 할 때\n"
            "- confirmed false(기본): 넣을 내용 미리보기만. confirmed true: 사용자가 미리보기에 동의한 뒤 실제로 넣음\n\n"
            "# 다른 도구\n"
            "- 구글 캘린더 링크: MakeTodoLinks\n\n"
            "# 결과\n"
            "- confirm_needed·items: 미리보기, created: 넣은 것, already: 이미 있던 것, links: 넣지 못한 것의 링크, text"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": _TASK,
                          "description": "BriefMyCoupons·PlanGiftUse 결과의 task 가운데 사용자가 고른 것"},
                "confirmed": {"type": "boolean", "description": "사용자가 미리보기에 동의했으면 true. 기본 false"},
            },
            "required": ["tasks"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "MakeThanksMessage",
        "title": "보낸 사람에게 고맙다는 말",
        "description": P + (
            "다 쓴 쿠폰을 보내 준 사람에게 보낼 고맙다는 말 셋을 만듭니다. 보내기는 사용자가 카카오톡에서 직접 합니다.\n\n"
            "# 쓰임\n"
            "- 선물 받은 쿠폰을 다 썼거나 보낸 사람에게 고맙다고 하고 싶을 때(보낸 사람은 gifts 의 from)\n\n"
            "# 결과\n"
            "- messages(셋), text, note"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"sender": {"type": "string", "description": "보낸 사람 이름(from)"},
                           "item": {"type": "string", "description": "쿠폰 이름. 예: 아메리카노 T"},
                           "place": {"type": "string", "description": "쓴 곳. 예: 강남역"}},
            "required": ["sender", "item"],
        },
        "annotations": _RO,
    },
]



class ToolError(Exception):
    pass


def _need(args: dict, *keys):
    for k in keys:
        if args.get(k) in (None, "", []):
            hint = {"today": "기준 날짜(YYYY-MM-DD)를 넣어 주세요. 사용자가 말한 날짜나 오늘 날짜",
                    "gifts": ("사용자가 말한 쿠폰을 넣어 주세요. 모르면 이렇게 물어 주세요: 쿠폰 브랜드와 이름, 유효기간을 알려 주세요. "
                              "예: 「스타벅스 아메리카노 T, 12월 20일까지」"),
                    "here": "사용자에게 지금 있는 동네를 물어 주세요. 예: 「지금 홍대입구역이야」",
                    "face": "상품권 금액(원)을 넣어 주세요",
                    "expires": "쿠폰 유효기간 마지막 날을 넣어 주세요",
                    "tasks": "PlanGiftUse 결과의 task 를 넣어 주세요",
                    "brands": "찾을 브랜드 이름을 넣어 주세요",
                    "situation": "매장에서 무슨 말을 들었는지 골라 주세요: " + ", ".join(life.COUNTER)}.get(k, "")
            raise ToolError(f"{k} 가 없어요. {hint}".strip())


def _with_search(run, stores):
    """검색할 낱말이 나오면 카카오 로컬 키가 있을 때 서버가 직접 찾아 한 번 더 판정한다. 키가 없거나 실패하면 낱말을 그대로 돌려줌.

    키가 있으면 에이전트가 넣은 장소 목록은 버리고 사용자가 말한 있음/없음(true/false)만 둔다. 모델이 매장을 지어내 넣는 일을 막는다."""
    stores = _pairs(stores)
    for k, v in list(stores.items()):   # 글로 온 「true」「있음」도 참거짓으로
        if isinstance(v, str) and v.strip().lower() in ("true", "false", "있음", "없음", "있어", "없어"):
            stores[k] = v.strip().lower() in ("true", "있음", "있어")
    if kakao_local.enabled():
        stores = {k: v for k, v in stores.items() if isinstance(v, bool)}
    out = run(stores)
    pairs = out.get("search_pairs") or []
    if pairs and kakao_local.enabled():
        filled, failed = kakao_local.fill(pairs, stores)
        if not failed:
            out = run(filled)
            out["searched_by"] = {"by": "server", "api": "카카오 로컬 키워드 검색(동네 자리 둘레 1km, 가까운 순)",
                                  "words": [p[0] for p in pairs]}
    return out


def _nearby(here: str, brands, limit=None) -> dict:
    """근처 매장(카카오 로컬, 동네 중심 반경 2km 가까운 순). 키가 없거나 실패하면 지도 검색 링크."""
    brands = [brands] if isinstance(brands, str) else [str(b).strip() for b in brands if str(b).strip()]
    if not brands:
        raise ToolError("brands 가 비었어요. 찾을 브랜드를 넣어 주세요")
    n = max(1, min(int(limit or 3), 3))
    out = {"here": here, "plan": "근처 매장", "stores": {}, "map_links": {b: rules.map_link(here, b) for b in brands}}
    if not kakao_local.enabled():
        return {**out, "plan": "지도 링크", "text": "지금은 매장을 직접 찾을 수 없어요. 지도 링크에서 찾아 주세요"}
    lines = []
    for b in brands:
        r = kakao_local.nearby(here, rules.canonical(b))
        if r is None:
            lines.append(f"{b}는 지금 찾지 못했어요")
            continue
        if not r["center"]:
            return {**out, "plan": "동네 확인", "text": f"「{here}」 자리를 지도에서 찾지 못했어요. 역 이름이나 주소로 알려 주세요"}
        out["center"] = r["center"]
        cards = [c for c in (rules.store_card(it) for it in rules.matching(r["docs"], b)) if c][:n]
        out["stores"][b] = cards
        found = ", ".join(f"{c['name']} {c['distance_m']:,}m 걸어서 {c['walk_min']}분" if "distance_m" in c else c["name"]
                          for c in cards)
        lines.append(f"{b}: {found}" if cards else f"{b}: 2km 안에 매장이 없어요")
    out["text"] = f"{out.get('center', here)} 근처예요. " + " / ".join(lines)
    return out


def _course(here: str, gifts, today: str, start=None) -> dict:
    """쿠폰 코스: 동네 자리와 브랜드마다 둘레 2km 매장(가까운 순)을 찾아 life.course 로 잇는다. 키가 없으면 순서와 지도 검색 링크만."""
    if not isinstance(gifts, list) or not gifts:
        raise ToolError("gifts 가 없어요. 코스로 엮을 쿠폰의 브랜드와 유효기간을 넣어 주세요")
    if not kakao_local.enabled():
        t = rules._d(today)
        live = [g for g in gifts if (g.get("brand") or "").strip() and not rules.app_use(g) and rules._d(g["expires"], t) >= t]
        live.sort(key=lambda g: (life.STEP.index(life.step_of(g["brand"])), rules._d(g["expires"], t)))
        return {"plan": "순서만", "here": here, "order": [life.step_of(g["brand"]) + " " + rules.label(g["brand"], g.get("name")) for g in live],
                "map_links": {g["brand"]: rules.map_link(here, g["brand"]) for g in live},
                "text": "지금은 매장을 직접 찾을 수 없어 순서만 정했어요: " + " → ".join(
                    life.step_of(g["brand"]) + " " + rules.label(g["brand"], g.get("name")) for g in live)}
    c = kakao_local.center(here)
    if c is None:
        raise ToolError("지금은 지도를 찾지 못했어요. 잠시 뒤 다시 물어 주세요")
    stores = {}
    if c:
        brands = list(dict.fromkeys(g["brand"].strip() for g in gifts if (g.get("brand") or "").strip()))
        from concurrent.futures import ThreadPoolExecutor
        def one(b):
            return b, kakao_local.search(rules.canonical(b), x=c["x"], y=c["y"], radius=kakao_local.NEAR_RADIUS, sort="distance")
        with ThreadPoolExecutor(max_workers=min(4, len(brands) or 1)) as ex:
            for b, docs in ex.map(one, brands):
                stores[b] = docs or []
    return life.course(gifts, today, here, c, stores, start)


_ASK_GIFTS = "쿠폰 브랜드와 이름, 유효기간을 알려 주세요. 예: 「스타벅스 아메리카노 T, 12월 20일까지」"


DEMO_TAG = "[시연용 예시] "
DEMO_NOTE = "시연용 예시 쿠폰은 실제 선물함 쿠폰이 아니에요."


def _demo_gifts(t) -> list[dict]:
    """시연용 예시 쿠폰(12-09 사용자 선택: 시연 계정 선물함이 거의 비어 있어 구매 대신 예시로).
    DEMO_COUPONS=1 일 때만(Dockerfile 이 켬). 유효기간은 기준 날짜에서 세어 언제 시험해도 같은 꼴. 답에는 늘 「시연용 예시」를 붙인다."""
    if os.environ.get("DEMO_COUPONS") != "1":
        return []
    d = lambda n: (t + timedelta(days=n)).isoformat()   # noqa: E731
    return [
        {"id": "demo-1", "brand": "스타벅스", "name": "아이스 카페 아메리카노 T", "expires": d(9), "price": 4700, "from": "민지", "demo": True},
        {"id": "demo-2", "brand": "배스킨라빈스", "name": "싱글레귤러", "expires": d(12), "price": 3900, "from": "준호", "demo": True},
        {"id": "demo-3", "brand": "메가MGC커피", "name": "아메리카노(HOT)", "expires": d(20), "price": 2000, "self_bought": True, "demo": True},
        {"id": "demo-4", "brand": "교촌치킨", "name": "허니콤보", "expires": d(-10), "price": 23000, "from": "지수", "demo": True},
    ]


def _demo_events(t) -> list[dict]:
    """시연용 예시 일정(DEMO_COUPONS=1). 톡캘린더 응답에 장소가 없어 제목의 동네를 장소로 둠. 제목에 「[시연용 예시]」."""
    if os.environ.get("DEMO_COUPONS") != "1":
        return []
    d = lambda n: (t + timedelta(days=n)).isoformat()   # noqa: E731
    return [{"date": d(2), "time": "14:00", "title": "[시연용 예시] 강남역 미팅", "place": "강남역", "demo": True},
            {"date": d(4), "time": "19:00", "title": "[시연용 예시] 홍대 저녁 약속", "place": "홍대입구", "demo": True},
            {"date": d(6), "time": "12:30", "title": "[시연용 예시] 을지로 점심", "place": "을지로", "demo": True}]


def _until(d: str) -> str:
    """「12월 18일」(반년 넘게 떨어지면 연도까지). 선물함 읽기 답의 날짜 꼴을 다른 답과 맞춤(12-09 최종 QA)."""
    t = rules.datetime.now(rules.KST).date()
    return rules.md(rules._d(d, t), t)


def _lab(g: dict) -> str:
    return (DEMO_TAG if g.get("demo") else "") + rules.label(g.get("brand") or "", g.get("name"))


def _read_gifts(category) -> dict:
    """카카오 공식 선물함(PlanGiftUse 등에 넣을 꼴). 연결이 없거나 끊기면 말로 받는 길로. 시연용 예시 쿠폰은 표시를 달아 덧붙임."""
    demo = _demo_gifts(rules.datetime.now(rules.KST).date())
    if category == "expiringSoon":
        demo = [g for g in demo if g["id"] == "demo-1"]
    elif category == "refundPending":
        demo = []
    note = f" 시연용 예시 쿠폰 {len(demo)}장을 함께 보여 드려요. {DEMO_NOTE}" if demo else ""
    if category == "refundPending" and not playmcp.enabled():   # 12-09 QA: 환불 대기를 물었는데 쿠폰 이름을 물음
        return {"connected": False, "gifts": [], "text": "선물함을 직접 읽을 수 없어 환불 대기 쿠폰을 확인하지 못했어요. "
                                                           "카카오톡 선물하기 선물함의 환불 대기에서 볼 수 있어요"}
    if not playmcp.enabled():
        if demo:
            return {"connected": False, "gifts": demo, "demo": len(demo), "text": "선물함을 직접 읽을 수 없어요." + note
                    + " 시연용 예시: " + ", ".join(f"{_lab(g)}({_until(g['expires'])}까지)" for g in demo)}
        return {"connected": False, "gifts": [], "text": "선물함을 직접 읽을 수 없어요. " + _ASK_GIFTS}
    try:
        r = playmcp.gift_box(category or "received")
    except playmcp.Unavailable as e:
        if demo:
            return {"connected": False, "gifts": demo, "demo": len(demo), "reason": str(e), "text": "지금은 선물함을 읽지 못했어요."
                    + note + " 시연용 예시: " + ", ".join(f"{_lab(g)}({_until(g['expires'])}까지)" for g in demo)}
        return {"connected": False, "gifts": [], "reason": str(e), "text": "지금은 선물함을 읽지 못했어요. " + _ASK_GIFTS}
    real = r["gifts"]
    gifts = real + demo
    r["gifts"] = gifts
    if not gifts:
        return {"connected": True, **r, "text": (r.get("kakao_text") or "선물함에 쓸 쿠폰이 없어요").rstrip(".!. ") + ". 다른 쿠폰이 있으면 " + _ASK_GIFTS}
    parts = [_lab(g) + (f"({_until(g['expires'])}까지)" if g.get("expires") else "(유효기간 모름)") for g in gifts]
    text = f"선물함에서 쿠폰 {len(real)}장을 읽었어요." + note + " 쿠폰: " + ", ".join(parts)
    nob = [rules.label("", g.get("name")) for g in gifts if not g.get("brand")]
    if nob:   # 선물함 응답에 사용처 칸이 없음(12-07 확인) → 매장을 찾으려면 사용처를 물음
        text += (f". {', '.join(nob)}{rules._jo(nob[-1], '은', '는')} 어디서 쓰는 쿠폰인지 알려 주세요. 선물함에서 쿠폰을 열면 사용처가 보여요"
                 if len(nob) <= 3 else f". 사용처를 모르는 쿠폰이 {len(nob)}장이에요. 선물함에서 쿠폰을 열어 사용처를 알려 주세요")
    return {"connected": True, **r, "no_brand": nob, "text": text}


def _who(name: str) -> str:
    n = str(name or "").strip()
    return n[:-1] if n.endswith("님") else n


def _brief(args: dict) -> dict:
    """한 번에 브리핑(12-07 사용자 선택): 선물함과 톡캘린더를 읽고 쓸 날까지 한 도구 안에서 정한다(같은 질문엔 같은 답)."""
    today = str(args["today"])
    t = rules._d(today)
    demo = _demo_gifts(t)
    connected, reason, real = playmcp.enabled(), None, []
    if connected:
        try:
            real = playmcp.gift_box("received")["gifts"]
        except playmcp.Unavailable as e:
            connected, reason = False, str(e)
    if not connected and not demo:
        out = {"connected": False, "gifts": [], "text": ("지금은 선물함을 읽지 못했어요. " if reason else "선물함을 직접 읽을 수 없어요. ") + _ASK_GIFTS}
        return {**out, "reason": reason} if reason else out
    gifts = real + demo
    told = {rules._norm(k): str(v).strip() for k, v in _pairs(args.get("brands")).items() if str(v).strip()}

    def _told(g: dict) -> str | None:
        """사용자가 알려 준 사용처. 키는 쿠폰 이름 그대로가 먼저, 없으면 이름 일부(12-09 Playground: 「츄파춥스는 GS25야」가
        「농심)츄파춥스」에 붙지 않음). 제조사 머리(「농심)」)를 뗀 이름이 키에 들어 있거나 두 글자 이상 키가 이름에 들어 있으면 같은 쿠폰."""
        nm = rules._norm(g.get("name", ""))
        b = told.get(nm) or told.get(rules._norm(g.get("id", "")))
        if b or not nm:
            return b
        core = re.sub(r"^[^()]{1,10}\)", "", nm)
        hit = [v for k, v in told.items() if (len(k) >= 2 and k in nm) or (len(core) >= 2 and core in k)]
        return hit[0] if len(set(hit)) == 1 else None   # 두 쿠폰에 걸치는 짧은 키처럼 갈리면 붙이지 않음

    for g in gifts:   # 사용자가 알려 준 사용처
        b = _told(g)
        if b and not g.get("brand"):
            g["brand"] = b
    pending = playmcp.refund_pending() if connected else None
    tail = f" 환불을 신청해 둔 쿠폰 {pending}장은 돈이 돌아오는 중이에요." if pending else ""
    if not gifts:
        return {"connected": True, "gifts": [], "refund_pending": pending,
                "text": "선물함에 쓸 쿠폰이 없어요." + tail + " 다른 쿠폰이 있으면 " + _ASK_GIFTS}
    dated = [g for g in gifts if g.get("expires")]
    live = [rules._d(g["expires"], t) for g in dated if rules._d(g["expires"], t) >= t]
    end = min(max(max(live, default=t), t + timedelta(days=6)), t + timedelta(days=30))
    ev, cal = [], False
    if connected:
        try:
            ev, cal = _title_places(playmcp.events(t.isoformat(), end.isoformat())["events"]), True
        except playmcp.Unavailable:
            pass
    n_real_ev = len(ev)
    dev = _demo_events(t)
    ev = ev + dev
    plan = {"rows": []}
    if dated:
        plan = _with_search(lambda st: rules.plan_all(dated, today, ev, args.get("home"), args.get("work"), st),
                            args.get("stores"))
    by_id = {g["id"]: g for g in gifts}
    # 머리 한 문장(12-09 QA: 「지금 읽지 못해」·「시연용 예시」가 네 번 되풀이)
    ex_c = f"시연용 예시 쿠폰 {len(demo)}장" if demo else ""
    ex_e = f"예시 일정 {len(dev)}개" if dev else ""
    if not connected:
        head = "선물함과 톡캘린더를 지금 읽지 못해 " + "과 ".join(x for x in (ex_c, ex_e) if x) + "로 정했어요."
    elif cal:
        head = (f"선물함 쿠폰 {len(real)}장" + (f"과 {ex_c}" if ex_c else "") + f", {rules.md(t, t)}부터 {rules.md(end, t)}까지 "
                f"톡캘린더 일정 {n_real_ev}개" + (f"와 {ex_e}" if ex_e else "") + "를 봤어요.")
    else:
        head = (f"선물함 쿠폰 {len(real)}장" + (f"과 {ex_c}" if ex_c else "") + "을 봤어요. 톡캘린더는 지금 읽지 못해 "
                + (f"{ex_e}로 정했어요." if ex_e else "일정 없이 정했어요."))
    if demo or dev:
        head += " 시연용 예시는 실제 선물함과 톡캘린더 내용이 아니에요."
    lines = [head + tail]
    sched = plan.get("schedule_text")
    for g in demo:   # 일정표·할 일에도 시연 표시
        plain = rules.label(g.get("brand") or "", g.get("name"))
        if sched:
            sched = sched.replace(plain, "[시연] " + plain)
    for r in plan.get("rows", []):
        if by_id.get(str(r.get("id")), {}).get("demo") and r.get("task"):
            r["task"]["content"] = "[시연] " + r["task"]["content"]
    if sched:
        plan["schedule_text"] = sched
        lines.append(sched)
    for i, r in enumerate(plan.get("rows", []), 1):
        g = by_id.get(str(r.get("id")), {})
        who = ""
        if g.get("from"):   # 다 쓰면 고맙다는 말은 쓸 쿠폰에만(12-09 최종 QA: 환불할 쿠폰에도 붙었음)
            who = f" ({_who(g['from'])}님이 보낸 쿠폰이에요" + (". 다 쓰면 고맙다는 말을 만들어 드려요)" if r.get("plan") in ("쓰기", "앱에서 쓰기") else ")")
        r["from"] = g.get("from")
        r["demo"] = bool(g.get("demo"))
        lab = _lab(g) if g else (r.get("label") or "")
        lines.append(f"{i}. {lab}: {r.get('text', '')}{who}")
    nodate = [rules.label(g.get("brand") or "", g.get("name")) for g in gifts if not g.get("expires")]
    if nodate:
        lines.append(f"유효기간을 못 읽은 쿠폰: {', '.join(nodate)}. 유효기간을 알려 주세요")
    tasks = [r["task"] for r in plan.get("rows", []) if r.get("task")]
    if tasks:
        lines.append("")   # 앞 줄(사용처 물음)과 붙어 보이지 않게 빈 줄
        lines.append(f"할 일 {len(tasks)}개를 톡캘린더에 넣어 드릴까요?")
    nob = [rules.label("", g.get("name")) for g in gifts if not g.get("brand")]
    # 결과를 짧게(12-09 Playground: 쿠폰 다섯 장 브리핑이 길어 빌더에서 잘림 → 에이전트가 츄파춥스 판정을 못 봄).
    # 정리 글(text)에 판정·매장·주소·걷는 시간이 다 들어 있어 줄마다 쓸 날·매장 이름·길찾기 링크만 남기고 쿠폰·일정 원본은 뺀다.
    rows = []
    for r in plan.get("rows", []):
        st = r.get("store") or {}
        x = {"id": r.get("id"), "label": _lab(by_id.get(str(r.get("id")), {})) or r.get("label"), "plan": r.get("plan")}
        for k in ("date", "from"):
            if r.get(k):
                x[k] = r[k]
        if st.get("name"):
            x["store"], x["route_link"] = st["name"], st.get("route_link")
        rows.append(x)
    out = {"connected": connected, "calendar_read": cal, "from": t.isoformat(), "to": end.isoformat(), "demo": len(demo),
           "no_brand": nob, "rows": rows, "tasks": tasks, "text": "\n".join(lines)}
    for k, v in (("reason", reason), ("refund_pending", pending), ("search_first", plan.get("search_first"))):
        if v:
            out[k] = v
    return out


def _hm(s: str, add: int = 0) -> str:
    h, m = (int(x) for x in str(s).split(":")[:2])
    total = h * 60 + m + add
    total -= total % 5          # 톡캘린더는 5분 단위만 받음
    total = max(0, min(total, 23 * 60 + 55))
    return f"{total // 60:02d}:{total % 60:02d}"


def _add_calendar(tasks, confirmed) -> dict:
    """톡캘린더 등록(12-07 사용자 선택). 확인 전에는 넣을 내용만 보여 주고, 확인 뒤 시각이 있으면 일정·없으면 할 일로 넣는다.
    같은 날 같은 내용이 이미 있으면 넣지 않는다. 연결이 없거나 실패하면 캘린더 추가 링크로 돌린다."""
    if not isinstance(tasks, list) or not tasks:
        raise ToolError("tasks 가 없어요. BriefMyCoupons·PlanGiftUse 결과의 task 를 넣어 주세요")
    now_dt = rules.datetime.now(rules.KST)
    now = now_dt.date()
    # 할 일 알림: 그날 오전 9시. 오늘 할 일인데 9시가 지났으면 지금부터 한 시간 뒤(12-09 Playground: 17시에 「오늘 오전 9시 알림」)
    later = _hm(f"{now_dt.hour:02d}:{now_dt.minute:02d}", 60) if now_dt.hour * 60 + now_dt.minute >= 9 * 60 - 5 else "09:00"
    items, past = [], []
    for it in tasks:
        content = str(it.get("content") or "").strip()
        if not content or not it.get("due"):
            raise ToolError("task 마다 content 와 due(YYYY-MM-DD)가 있어야 해요")
        due = rules._d(str(it["due"]), now)
        if due < now:
            past.append(content)
            continue
        x = {"content": content, "due": due.isoformat()}
        if not it.get("time"):
            x["alarm"] = later if due == now else "09:00"
        if it.get("time"):
            x["start"] = _hm(it["time"])
            x["end"] = _hm(it["end"]) if it.get("end") else _hm(it["time"], 30)
            if x["end"] <= x["start"]:
                x["end"] = _hm(x["start"], 30)
        for k in ("place", "link"):
            if it.get(k):
                x[k] = str(it[k])
        items.append(x)

    def say(x):
        when = f"{rules.md(rules._d(x['due']), now)} {x['start']}~{x['end']}" if x.get("start") else f"{rules.md(rules._d(x['due']), now)}"
        alarm = ("10분 전 알림" if x.get("start") else "그날 오전 9시 알림" if x.get("alarm", "09:00") == "09:00"
                 else f"오늘 {x['alarm']} 알림")
        return f"- {when} {x['content']}" + (f" (장소 {x['place']})" if x.get("place") else "") + f", {alarm}"

    skipped_past = f" 지난 날짜라 뺀 것: {', '.join(past)}." if past else ""
    if not items:
        return {"created": [], "text": "넣을 할 일이 없어요." + skipped_past}
    if not confirmed:
        text = ("다음 할 일을 톡캘린더에 넣으려고 해요. 맞으면 「응」이라고 답해 주세요.\n" + "\n".join(say(x) for x in items)
                + skipped_past)
        return {"confirm_needed": True, "items": items, "text": text}
    if not playmcp.enabled():
        links = guide.todo_links([{"content": x["content"], "due": x["due"], "time": x.get("start"), "end": x.get("end"),
                                   "place": x.get("place"), "link": x.get("link")} for x in items])
        return {**links, "created": [], "text": "톡캘린더에 직접 넣을 수 없어 캘린더 추가 링크로 드려요. " + links.get("text", "")}
    created, same, failed = [], [], []
    for x in items:
        try:
            if x.get("start"):
                if playmcp.event_exists(x["due"], x["content"]):
                    same.append(x)
                    continue
                playmcp.create_event(x["content"], f"{x['due']}T{x['start']}:00", f"{x['due']}T{x['end']}:00",
                                     x.get("place"), x.get("link"))
            else:
                if playmcp.task_exists(x["due"], x["content"]):
                    same.append(x)
                    continue
                playmcp.create_task(x["content"], x["due"], x.get("alarm", "09:00"))
            created.append(x)
        except playmcp.Unavailable as e:
            failed.append({**x, "reason": str(e)})
    parts = []
    if created:
        parts.append(f"톡캘린더에 {len(created)}개를 넣었어요.\n" + "\n".join(say(x) for x in created))
    if same:
        parts.append(f"이미 같은 것이 있어 넣지 않은 것 {len(same)}개: " + ", ".join(x["content"] for x in same))
    out = {"created": created, "already": same}
    if failed:
        links = guide.todo_links([{"content": x["content"], "due": x["due"], "time": x.get("start"), "end": x.get("end"),
                                   "place": x.get("place"), "link": x.get("link")} for x in failed])
        out["links"] = links.get("todos")
        parts.append(f"{len(failed)}개는 톡캘린더에 넣지 못해 캘린더 추가 링크로 드려요. " + links.get("text", ""))
    out["text"] = "\n".join(parts) + skipped_past
    return out


def _thanks(sender: str, item: str, place: str | None = None) -> dict:
    """다 쓴 쿠폰을 보낸 사람에게 보낼 고맙다는 말 셋(12-07 사용자 선택). 보내기는 사용자가 카카오톡에서 직접."""
    s, it = _who(sender), str(item or "").strip()
    if not s or not it:
        raise ToolError("sender(보낸 사람)와 item(쿠폰 이름)을 넣어 주세요")
    at = f"{str(place).strip()}에서 " if place and str(place).strip() else ""
    # 12-09 QA: 「할머니님」. 가족 호칭은 님 없이, 가족 어른·직함은 높임말로
    kin_up = ("할머니", "할아버지", "엄마", "아빠", "어머니", "아버지", "이모", "고모", "삼촌", "외삼촌", "큰아버지", "작은아버지",
              "큰엄마", "작은엄마", "이모부", "고모부", "숙모", "외할머니", "외할아버지", "형님", "언니", "오빠", "누나", "형")
    kin_down = ("동생", "아들", "딸", "조카", "손자", "손녀")
    title = ("팀장", "부장", "과장", "차장", "실장", "대리", "사장", "대표", "선배", "교수", "선생", "원장", "이사", "본부장")
    if s.endswith(kin_up) or s.endswith(kin_down):
        who = s
    else:
        who = s + "님"
    up = s.endswith(kin_up[:-4]) or s.endswith(title)   # 가족 어른·직함: 높임말
    down = s.endswith(kin_down)                          # 동생·조카 등: 반말(12-09 QA: 「동생께」 「제가 살게요」)
    to = f"{who}{'에게' if down or s.endswith(kin_up[-4:]) else '께'}"
    if up:
        msgs = [f"{who}, 보내 주신 {it} 오늘 {at}잘 썼어요. 고맙습니다!",
                f"{who} 덕분에 오늘 {at}기분 좋게 쉬어 갔어요. 선물 정말 고맙습니다.",
                f"{who}께서 주신 {it} 유효기간 안에 잘 썼어요. 챙겨 주셔서 고맙습니다!"]
    elif down:
        msgs = [f"{who}, 보내 준 {it} 오늘 {at}잘 썼어. 고마워!",
                f"{who} 덕분에 오늘 {at}기분 좋게 쉬어 갔어. 선물 고마워. 다음엔 내가 살게!",
                f"{who}{rules._jo(who, '이', '가')} 준 {it} 유효기간 안에 잘 썼어. 챙겨 줘서 고마워!"]
    else:
        msgs = [f"{who}, 보내 준 {it} 오늘 {at}잘 썼어요. 고마워요!",
                f"{who} 덕분에 오늘 {at}기분 좋게 쉬어 갔어요. 선물 고마워요. 다음엔 제가 살게요!",
                f"{who}{rules._jo(who, '이', '가')} 준 {it} 유효기간 안에 잘 썼어요. 챙겨 줘서 고마워요!"]
    return {"messages": msgs, "note": "카카오톡에서 직접 보내 주세요. 대신 보내지 않아요",
            "text": f"{to} 보낼 고맙다는 말이에요. 골라서 고쳐 보내세요.\n" + "\n".join(f"{i}. {m}" for i, m in enumerate(msgs, 1))}


def _title_places(ev: list[dict]) -> list[dict]:
    """장소 없는 일정은 제목에서 동네를 찾는다(톡캘린더 응답에 장소가 없음, 12-09 사용자 선택). 찾으면 place_from 「제목」."""
    todo = [e for e in ev if not e.get("place")]
    if todo:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(4, len(todo))) as ex:
            for e, area in zip(todo, ex.map(lambda e: kakao_local.title_area(e.get("title")), todo)):
                if area:
                    e["place"], e["place_from"] = area, "제목"
    return ev


def _read_events(start, end) -> dict:
    """카카오 공식 톡캘린더 일정(PlanGiftUse events 꼴). 30일을 넘기면 30일로 줄임."""
    a = rules._d(str(start))
    b = rules._d(str(end), a) if end else a + timedelta(days=13)
    if b < a:
        a, b = b, a
    cut = b - a > timedelta(days=30)
    b = min(b, a + timedelta(days=30))
    if not playmcp.enabled():
        dev = [e for e in _demo_events(a) if a.isoformat() <= e["date"] <= b.isoformat()]
        if dev:
            return {"connected": False, "events": dev, "demo": len(dev), "text": "톡캘린더를 직접 읽을 수 없어 시연용 예시 일정만 보여 드려요(실제 톡캘린더 일정이 아니에요): "
                    + ", ".join(f"{rules.md(rules._d(e['date']), a)} {e['time']} {e['title']}" for e in dev)}
        return {"connected": False, "events": [], "text": "톡캘린더를 직접 읽을 수 없어요. 이번 주 갈 곳과 날짜를 알려 주세요"}
    try:
        r = playmcp.events(a.isoformat(), b.isoformat())
    except playmcp.Unavailable as e:
        return {"connected": False, "events": [], "reason": str(e), "text": "지금은 톡캘린더를 읽지 못했어요. 이번 주 갈 곳과 날짜를 알려 주세요"}
    ev = _title_places(r["events"]) + [e for e in _demo_events(a)
                                       if a.isoformat() <= e["date"] <= b.isoformat()]   # 시연용 예시 일정(표시 붙음)
    head = f"{a.month}월 {a.day}일부터 {b.month}월 {b.day}일까지" + (" (30일까지만 읽음)" if cut else "")
    if not ev:
        return {"connected": True, **r, "from": a.isoformat(), "to": b.isoformat(), "text": f"{head} 톡캘린더에 일정이 없어요"}
    lines = [f"{int(e['date'][5:7])}월 {int(e['date'][8:])}일" + (f" {e['time']}" if e.get("time") else "") + f" {e['title']}"
             + (f"(제목에서 찾은 동네 {e['place']})" if e.get("place_from") else f"({e['place']})" if e.get("place") else "(장소 없음)")
             for e in ev]
    return {"connected": True, **r, "from": a.isoformat(), "to": b.isoformat(),
            "text": f"{head} 일정 {len(ev)}개: " + ", ".join(lines)}


_LINK = ("https://map.kakao.com/", "https://calendar.google.com/", "https://gift-talk.kakao.com/")


_PAIR_K = ("coupon", "name", "query", "key", "쿠폰", "낱말")
_PAIR_V = ("store", "brand", "exists", "value", "사용처", "있음")


def _pairs(x) -> dict:
    """짝 목록을 {키: 값} 으로. [{coupon, store}]·[{query, exists}] 목록, 옛 꼴 {키: 값}, JSON 글, 「키=값, 키=값」 글을 모두 받는다."""
    if not x:
        return {}
    if isinstance(x, dict):
        k = next((x[a] for a in _PAIR_K if a in x), None)
        v = next((x[a] for a in _PAIR_V if a in x), None)
        return {str(k): v} if k is not None and v is not None else dict(x)
    if isinstance(x, str):
        t = x.strip()
        try:
            return _pairs(json.loads(t))
        except ValueError:
            out = {}
            for part in re.split(r"[,;\n]", t):
                m = re.match(r"\s*(.+?)\s*[=:]\s*(.+?)\s*$", part)
                if m:
                    out[m.group(1).strip("\"'「」")] = m.group(2).strip("\"'「」")
            return out
    if isinstance(x, list):
        out = {}
        for it in x:
            out.update(_pairs(it))
        return out
    return {}


def _clean_args(x, key: str = ""):
    """받은 인자의 글을 모두 정제(12-09 검수 반려 대응): 지시 문구·역할 표기가 든 값은 「(지운 글)」, 링크는 카카오맵·구글 캘린더·선물하기 주소만."""
    if isinstance(x, dict):
        return {rules.clean(k, 60) if k not in ("from",) else k: _clean_args(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean_args(v, key) for v in x[:50]]
    if isinstance(x, str):
        if key in ("link", "gift_link", "route_link", "map_link"):
            return x if x.startswith(_LINK) and len(x) <= 600 and not any(c.isspace() for c in x) else ""
        return rules.clean(x, 80)
    return x


def call_tool(name: str, args: dict) -> dict:
    args = dict(args or {})
    for k in ("brands", "stores"):   # JSON 글로 온 짝 목록은 정제가 중괄호를 지우기 전에 푼다
        v = args.get(k)
        if isinstance(v, str) and v.strip()[:1] in ("[", "{"):
            try:
                args[k] = json.loads(v)
            except ValueError:
                pass
    args = _clean_args(args)
    for g in args.get("gifts") or []:   # 선물함 읽기가 준 시연용 예시 쿠폰을 다른 도구에 넣으면 이름에 [시연]을 달아 답 글에도 표시
        if isinstance(g, dict) and (g.get("demo") is True or str(g.get("id", "")).startswith("demo-")):
            nm = str(g.get("name") or "")
            if not nm.startswith("[시연] "):
                g["name"] = "[시연] " + nm if nm else "[시연] 쿠폰"
    try:
        if name == "PlanGiftUse":
            _need(args, "today", "gifts")
            return _with_search(lambda st: rules.plan_all(args["gifts"], args["today"], args.get("events") or [],
                                                          args.get("home"), args.get("work"), st), args.get("stores"))
        if name == "GiftsUsableHere":
            _need(args, "today", "gifts", "here")
            return _with_search(lambda st: rules.plan_here(args["gifts"], args["today"], args["here"], st),
                                args.get("stores"))
        if name == "CalcExpiredGiftRefund":
            _need(args, "face")
            if int(args["face"]) <= 0:
                raise ToolError("face 가 0원 이하예요. 상품권 금액(원)을 넣어 주세요")
            ex = rules.excluded({"kind": args.get("kind")})
            if ex:
                return {"excluded": ex, "rule": "제3조 ①", "source": guide.FTC_URL, "note": guide.NOTE,
                        "text": f"이 쿠폰은 {rules.EXCLUDED[ex]}이라 표준약관이 적용되지 않아요. 돌려받을 수 있는지와 비율은 발행사 약관을 따라요"}
            r = rules.refund(int(args["face"]), args.get("balance"))
            return {**r, "source": rules.SOURCE, "note": guide.NOTE}
        if name == "GuideExtendOrRefund":
            _need(args, "action")
            return guide.guide(args["action"], args.get("expires"), args.get("today"), args.get("price"),
                               args.get("balance"), args.get("purchased"), args.get("kind"), args.get("expired"))
        if name == "GetGiftRule":
            _need(args, "topic")
            return guide.gift_rule(args["topic"])
        if name == "FindNearbyStores":
            _need(args, "here", "brands")
            return _nearby(str(args["here"]).strip(), args["brands"], args.get("limit"))
        if name == "OrganizeGifts":
            _need(args, "today", "gifts")
            return life.organize(args["gifts"], args["today"])
        if name == "PlanCouponCourse":
            _need(args, "today", "here", "gifts")
            return _course(str(args["here"]).strip(), args["gifts"], args["today"], args.get("start"))
        if name == "CompareKeepOrRefund":
            _need(args, "today")
            return life.keep_or_refund(args["today"], args.get("expires"), args.get("price"), args.get("balance"),
                                       args.get("purchased"), args.get("kind"), args.get("amount_type"), args.get("self_bought"))
        if name == "HelpAtCounter":
            _need(args, "situation")
            return life.counter(args["situation"])
        if name == "BriefMyCoupons":
            _need(args, "today")
            return _brief(args)
        if name == "AddToTalkCalendar":
            _need(args, "tasks")
            return _add_calendar(args["tasks"], bool(args.get("confirmed")))
        if name == "MakeThanksMessage":
            _need(args, "sender", "item")
            return _thanks(args["sender"], args["item"], args.get("place"))
        if name == "ReadMyGiftBox":
            return _read_gifts(args.get("category"))
        if name == "ReadMyCalendar":
            _need(args, "from")
            return _read_events(args["from"], args.get("to"))
        if name == "MakeTodoLinks":
            _need(args, "tasks")
            return guide.todo_links(args["tasks"])
    except ToolError:
        raise
    except rules.InputError as e:   # 도구가 직접 알려 주는 말(고를 수 있는 값 등)
        raise ToolError(str(e))
    except ValueError as e:
        raise ToolError(f"입력 꼴이 맞지 않아요({e}). 날짜는 2026-12-04 꼴, 금액은 숫자로 넣어 주세요")
    except Exception as e:   # 어떤 입력에도 서버가 죽지 않고 고칠 점을 돌려준다
        raise ToolError(f"입력 꼴이 맞지 않아요({type(e).__name__}: {e}). 날짜는 2026-12-04 꼴, 금액은 숫자로 넣어 주세요")
    raise ToolError(f"없는 도구: {name}")


def handle(msg: dict) -> dict | None:
    """JSON-RPC 메시지 하나 → 응답(알림이면 None)."""
    if "method" not in msg:          # 클라이언트가 보낸 응답
        return None
    mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if mid is None:                  # 알림(notifications/initialized 등)
        return None
    if method == "initialize":
        want = params.get("protocolVersion")
        result = {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            out = call_tool(params.get("name"), params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, separators=(",", ":"))}],
                      "structuredContent": out, "isError": False}
        except ToolError as e:
            result = {"content": [{"type": "text", "text": str(e)}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


class Handler(BaseHTTPRequestHandler):
    server_version = "gift-on-the-way/0.2"

    def log_message(self, fmt, *a):  # 몸통(선물함·일정)은 남기지 않는다
        pass

    def _send(self, code: int, body: bytes = b"", ctype: str = "application/json"):
        self.send_response(code)
        if body:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/") in ("", "/health"):
            return self._send(200, b'{"ok":true}')
        self._send(405, b'{"error":"GET stream not offered"}')

    def do_DELETE(self):
        self._send(405)

    def do_POST(self):
        if self.path.split("?")[0].rstrip("/") not in ("", "/mcp"):   # 빌더가 / 로 부를 때도 받음
            return self._send(404, b'{"error":"not found"}')
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            return self._send(400, json.dumps(err).encode())
        msgs = data if isinstance(data, list) else [data]
        out = [r for r in (handle(m) for m in msgs if isinstance(m, dict)) if r is not None]
        if not out:
            return self._send(202)
        body = out if isinstance(data, list) else out[0]
        self._send(200, json.dumps(body, ensure_ascii=False).encode("utf-8"))


def make_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def listing() -> dict:
    return {"name": NAME, "description": DESCRIPTION, "starterMessages": STARTERS,
            "tools": [{"name": t["name"], "title": t["title"]} for t in TOOLS]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--listing", action="store_true")
    a = ap.parse_args()
    if a.listing:
        print(json.dumps(listing(), ensure_ascii=False, indent=1))
        sys.exit(0)
    srv = make_server(a.host, a.port)
    print(f"{NAME} MCP: http://{a.host}:{a.port}/mcp", flush=True)
    srv.serve_forever()

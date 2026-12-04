"""가는 길 쿠폰 MCP 서버 — Streamable HTTP, 파이썬 표준 라이브러리만, 받은 값을 저장하지 않는다.

    python -I server.py                       # http://127.0.0.1:8765/mcp
    python -I server.py --host 0.0.0.0 --port 8080
    python -I server.py --listing             # 등록용 이름·설명·시작 문장 출력

도구 열하나는 판정·계산·안내만 한다(12-05 기프티콘을 받은 뒤의 순서로 넓힘: 캘린더 쿠폰함·쿠폰 코스·안 쓸 때 비교·매장 대처). 쿠폰과 일정은 사용자가 말한 것을 받고, 매장 확인은 카카오 로컬 키워드 검색
(KAKAO_REST_API_KEY 가 있을 때)으로 서버가 직접 한다(동네 자리 둘레 1km, 가까운 순). 할 일은 캘린더 「일정 추가」 링크로
돌려주고 대신 등록하지 않는다. 키가 있으면 에이전트가 넣은 장소 목록은 쓰지 않고(지어낸 매장 막기) 사용자가 말한 있음/없음만 둔다.
2026-12-04 Be My Agent 빌더에 카카오 공식 MCP(선물하기·톡캘린더·카카오맵)가 없어 선물함 조회·할 일 등록 입력을 뺐다.
"""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guide  # noqa: E402
import kakao_local  # noqa: E402
import life  # noqa: E402
import rules  # noqa: E402

PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
NAME = "가는 길 쿠폰"
SERVER_INFO = {"name": "gift-on-the-way", "title": NAME, "version": "0.7.0"}
DESCRIPTION = (
    "선물함 쿠폰을 보면서 「이번 주에 갈 일 있겠지」 하다가 날짜를 넘긴 적 있나요? "
    "만료 30일 전부터 알림이 오지만 쓸 날과 장소는 여전히 내가 정해야 하죠. "
    "유효기간이 지나도 구매 뒤 5년 안에는 돈을 돌려받을 수 있는데 그마저 청구하지 않아 발행사로 넘어간 돈이 "
    "문화상품권 발행사 한 곳에서만 2020년 약 125억 원이었다는 보도도 있습니다(세계일보 2021-09-03).\n\n"
    "가는 길 쿠폰은 쿠폰을 지금 있는 동네와 이번 주 일정의 동네에 짝지어 쓸 날을 정해 드려요. 쿠폰과 일정은 말로 알려 주세요.\n"
    '- "지금 홍대인데 쓸 쿠폰 있어?" → 만료가 가까운 순서로 이 동네에서 쓸 쿠폰과 카카오맵 링크\n'
    '- "이번 주 쿠폰 정리해 줘" → 일정 장소에 매장이 있는 날을 골라 할 일 목록과 캘린더 추가 링크\n'
    "- 갈 동네에 매장이 없으면 만료 전 연장 요청 할 일, 이미 지났으면 돌려받을 금액과 청구 기한\n\n"
    "같은 쿠폰과 일정을 넣으면 늘 같은 답이 나오도록 규칙으로 판정합니다. "
    "반환 비율과 연장 기간은 2025년 9월 개정된 공정위 신유형 상품권 표준약관 조문 원문으로 보여 드려요. "
    "쿠폰과 일정은 서버에 남기지 않고 연장과 환불은 본인 확인이 필요해 신청 순서만 안내합니다."
)
STARTERS = [
    "2026년 12월 4일 기준이야. 지금 홍대입구야. 스타벅스 아메리카노 쿠폰(12월 20일까지)이랑 투썸 케이크 교환권(12월 12일까지) 여기서 쓸 수 있어?",
    "2026년 12월 4일 기준이야. 스타벅스 쿠폰이 12월 10일까지야. 9일 수요일에 강남역 미팅이 있어. 언제 어디서 쓰면 돼?",
    "유효기간 지난 3만 원 치킨 교환권 환불하면 얼마 받아?",
]
INSTRUCTIONS = (
    "카카오톡 선물하기 같은 모바일 쿠폰을 만료 전에 쓰도록 쓸 날과 동네를 정해 주는 도구 묶음입니다. "
    "쿠폰과 일정은 사용자가 말한 것만 넣고 모르는 칸은 사용자에게 묻습니다. "
    "매장이 있는지는 서버가 카카오 로컬 검색으로 직접 확인합니다. "
    "할 일은 MakeTodoLinks 로 캘린더 추가 링크를 만들어 보여 주고 대신 등록하지 않습니다. "
    "가까운 매장과 걸어서 몇 분인지는 FindNearbyStores 로 찾고 지도·길찾기 링크를 함께 보여 줍니다. "
    "받은 쿠폰 정리와 만료 알림은 OrganizeGifts, 여러 장을 한 번에 쓰는 코스는 PlanCouponCourse, 안 쓸 쿠폰은 CompareKeepOrRefund, "
    "매장에서 거절당하면 HelpAtCounter 를 씁니다. "
    "연장·환불은 본인 확인이 필요해 대신 처리하지 않고 GuideExtendOrRefund 로 순서만 안내합니다."
)
P = f"[{NAME}] "

_GIFT = {
    "type": "object",
    "description": "쿠폰 하나. 사용자가 말한 값만 넣고 모르는 값은 넣지 않습니다.",
    "properties": {
        "id": {"type": "string", "description": "선물 식별자(없으면 순번)"},
        "name": {"type": "string", "description": "상품명. 예: 아메리카노 T. 모르면 묻지 말고 넣지 않음(서버가 「브랜드 쿠폰」으로 부름)"},
        "brand": {"type": "string", "description": "브랜드·사용처. 예: 스타벅스. 모르면 넣지 않음"},
        "expires": {"type": "string", "description": ("유효기간 마지막 날. 2026-12-04 꼴. 사용자가 연도를 말하지 않았으면 "
                                                      "12-04 처럼 월-일만 넣으면 서버가 기준 날짜로 연도를 채움")},
        "price": {"type": "integer", "description": "상품권 금액(원)"},
        "balance": {"type": "integer", "description": "금액권의 남은 잔액(원). 교환권이면 넣지 않음"},
        "purchased": {"type": "string", "description": "구매일(반환 청구 기한 계산용). 모르면 넣지 않음"},
        "kind": {"type": "string", "enum": list(rules.EXCLUDED),
                 "description": ("표준약관 적용 밖인 쿠폰일 때만. 이벤트 경품처럼 발행사가 돈을 받지 않고 준 쿠폰은 「무상 제공」"
                                 "(친구가 사서 보낸 선물은 아님). 버스·기차 이용권은 「운송」, 통신 이용권은 「통신」, "
                                 "특정 영화·공연 관람권은 「특정 공연·영화 관람권」. 사용자가 말한 경우만 넣음")},
    },
    "required": ["expires"],
}
_STORES = {
    "type": "object",
    "description": ("보통 비워 둡니다(서버가 카카오 로컬 검색으로 직접 찾음). 서버가 검색하지 못해 search_first·search 가 오면 "
                    "사용자에게 그 동네에 매장이 있는지 묻고, 키는 그 「<동네> <브랜드>」 낱말 그대로, 값은 사용자가 있다고 하면 true, "
                    "없다고 하면 false. 장소 이름이나 목록을 지어내 넣지 않습니다(서버가 검색할 수 있으면 목록은 무시함)."),
    "additionalProperties": {},
}
_TODAY = {"type": "string", "description": ("기준 날짜(YYYY-MM-DD). 사용자가 「12월 1일 기준으로」처럼 날짜를 말하면 그 날짜, "
                                             "아니면 오늘 날짜")}
_RO = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}

TOOLS = [
    {
        "name": "PlanGiftUse",
        "title": "선물함 쿠폰 쓸 날 정하기",
        "description": P + (
            "선물함 쿠폰마다 만료 전에 쓸 날과 동네를 정합니다. 갈 동네에 매장이 없으면 연장 요청 할 일을, "
            "만료된 쿠폰은 공정위 신유형 상품권 표준약관(2025년 9월 개정) 기준 반환 금액과 청구 기한을 냅니다.\n\n"
            "# 언제 호출\n"
            "- \"이번 주 쿠폰 정리해 줘\", \"만료되는 쿠폰 언제 써?\", 선물함 만료 알림을 받았다는 말\n\n"
            "# 호출하지 않음\n"
            "- 지금 있는 동네에서 바로 쓸 쿠폰만 물으면 GiftsUsableHere\n"
            "- 선물 추천·구매·상품 검색은 다루지 않음\n\n"
            "# 입력 만들기(순서대로)\n"
            "1. today: 사용자가 기준 날짜를 말하면 그 날짜, 아니면 오늘 날짜\n"
            "2. gifts: 사용자가 말한 쿠폰. 브랜드와 유효기간만 있으면 바로 부름(상품명은 몰라도 됨). 쿠폰을 말하지 않았으면 브랜드와 유효기간을 물음\n"
            "3. events: 사용자가 말한 일정마다 date·title·place. 장소가 없으면 place 를 넣지 않음. 일정이 없으면 빈 목록\n"
            "4. home·work: 사용자가 말한 동네만. 추측하지 않음\n"
            "5. stores: 처음엔 비워 둠\n\n"
            "# 결과 다루기\n"
            "- search_first 가 있으면 서버가 매장을 찾지 못한 것. 그 동네에 매장이 있는지 사용자에게 묻고 답을 stores 에 true/false 로 넣어 다시 호출\n"
            "- plan 이 \"동네 필요\"면 자주 가는 동네 2곳을, \"사용처 확인\"이면 쿠폰 사용처를 사용자에게 물음. text 의 예문을 그대로 보여 줌\n"
            "- plan 이 \"앱에서 쓰기\"면 매장을 찾지 않는 앱 쿠폰, \"발행사 약관 확인\"이면 표준약관 적용 밖이라 비율을 말하지 않음\n"
            "- 줄마다 text 를 고치지 않고 그대로 보여 주고 map_link 가 있으면 함께 보여 줌\n"
            "- store 가 있으면 매장 이름·주소와 store.map_link(지도), store.route_link(길찾기)를 함께 보여 줌\n"
            "- schedule_text 가 있으면 맨 위에 이번 쓸 날 일정표로 보여 줌\n"
            "- task 를 캘린더에 넣고 싶어 하면 MakeTodoLinks 로 캘린더 추가 링크를 만들어 보여 줌\n"
            "- 연장·환불은 대신 처리하지 않음. GuideExtendOrRefund 로 순서를 안내"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "today": _TODAY,
                "gifts": {"type": "array", "items": _GIFT},
                "events": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"date": {"type": "string", "description": "일정 시작 날짜 또는 날짜시각"},
                                   "time": {"type": "string", "description": "일정 시작 시각 HH:MM(말했을 때만). 있으면 30분 전 알림 일정을 만듦"},
                                   "title": {"type": "string"},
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
            "# 언제 호출\n"
            "- \"지금 홍대인데 쓸 쿠폰 있어?\", \"강남역 근처에서 쓸 기프티콘\"처럼 동네가 들어간 말\n\n"
            "# 호출하지 않음\n"
            "- 동네를 말하지 않았으면 먼저 물음. 위치를 추측하지 않음\n"
            "- 이번 주 쓸 날을 정하는 일은 PlanGiftUse\n\n"
            "# 입력\n"
            "1. today: 사용자가 기준 날짜를 말하면 그 날짜, 아니면 오늘 날짜\n"
            "2. gifts: 사용자가 말한 쿠폰. 브랜드와 유효기간만 있으면 바로 부름(상품명은 몰라도 됨). 쿠폰을 말하지 않았으면 브랜드와 유효기간을 물음\n"
            "3. here: 사용자가 말한 동네 그대로\n"
            "4. stores: 비워 둠. search 가 오면 서버가 매장을 찾지 못한 것이니 사용자에게 그 동네에 매장이 있는지 물음\n\n"
            "# 결과\n"
            "- text 를 그대로 보여 줌. 이 동네에서 매장을 못 찾은 쿠폰(not_here), 앱에서 쓰는 쿠폰(app), 만료된 쿠폰(expired)의 반환 안내도 text 에 들어 있음. "
            "브랜드를 모르는 쿠폰(brand_unknown)은 사용처를 물음\n"
            "- use 줄에 store 가 있으면 store.map_link(지도)와 store.route_link(길찾기)를 함께 보여 줌"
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
            "# 언제 호출\n"
            "- \"만료된 3만 원 쿠폰 환불하면 얼마야?\"처럼 금액만 물을 때\n\n"
            "# 호출하지 않음\n"
            "- 선물함 전체 정리는 PlanGiftUse(만료된 쿠폰의 반환 금액도 함께 냄)\n"
            "- 어디서 어떻게 신청하는지는 GuideExtendOrRefund\n\n"
            "# 결과\n"
            "- 발행사 약관이 표준약관과 다르면 발행사 약관을 따른다는 말을 함께 전함\n"
            "- excluded 가 오면 표준약관 적용 밖이라 금액을 계산하지 않은 것. text 를 그대로 전함"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"face": {"type": "integer", "description": "상품권 금액(원)"},
                           "balance": {"type": "integer", "description": "금액권의 남은 잔액(원). 모르면 넣지 않음"},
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
            "# 언제 호출\n"
            "- \"이 쿠폰 연장하려면 어떻게 해?\", \"만료된 쿠폰 환불 어디서 해?\", PlanGiftUse 결과가 연장 요청·반환 청구일 때\n\n"
            "# 호출하지 않음\n"
            "- 금액만 물으면 CalcExpiredGiftRefund\n\n"
            "# 입력\n"
            "- action: 연장 또는 환불. 유효기간이 지난 쿠폰에 연장을 물으면 환불 안내로 바뀜\n"
            "- expires·today 는 PlanGiftUse 와 같은 값, price·balance·purchased 는 아는 것만\n"
            "- 유효기간 날짜를 모르면 expires 를 비우고 부름(순서만 안내). 사용자가 「지났어」 「안 지났어」라고 했으면 expired 에 true/false\n\n"
            "# 결과\n"
            "- steps 를 순서대로 보여 주고 버튼 이름은 앱 버전에 따라 다를 수 있다는 note 를 함께 전함"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"action": {"type": "string", "enum": ["연장", "환불"]},
                           "expires": {"type": "string", "description": "유효기간 마지막 날"},
                           "today": _TODAY,
                           "price": {"type": "integer", "description": "상품권 금액(원). 모르면 넣지 않음"},
                           "balance": {"type": "integer", "description": "금액권 잔액(원). 모르면 넣지 않음"},
                           "purchased": {"type": "string", "description": "구매일. 모르면 넣지 않음"},
                           "expired": {"type": "boolean", "description": "유효기간 날짜를 모를 때만: 지났으면 true, 안 지났으면 false"},
                           "kind": _GIFT["properties"]["kind"]},
            "required": ["action"],
        },
        "annotations": _RO,
    },
    {
        "name": "GetGiftRule",
        "title": "상품권 규칙 조문 원문",
        "description": P + (
            "반환 비율·연장·알림·유효기간의 근거인 공정위 신유형 상품권 표준약관 조문 원문과 출처를 돌려줍니다.\n\n"
            "# 언제 호출\n"
            "- \"왜 90%야?\", \"3개월 연장은 어디 나와?\", \"근거 보여 줘\"처럼 규칙의 근거를 물을 때\n\n"
            "# 호출하지 않음\n"
            "- 금액 계산은 CalcExpiredGiftRefund, 신청 순서는 GuideExtendOrRefund\n\n"
            "# 결과\n"
            "- text 를 따옴표로 그대로 인용하고 clause·source·checked 를 함께 보여 줌. 요약하거나 고쳐 쓰지 않음\n"
            "- 반환 비율(90·95·100%)의 근거를 물으면 rate_text(제5조 ⑤ 각 호 원문)도 함께 인용"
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
            "동네(역·건물·주소)를 중심으로 브랜드 매장을 가까운 순서로 찾고 거리, 걸어서 몇 분, 주소, 카카오맵 지도 링크와 길찾기 링크를 돌려줍니다. "
            "반경 2km 안, 브랜드마다 3곳까지입니다.\n\n"
            "# 언제 호출\n"
            "- \"홍대입구에서 제일 가까운 스타벅스 어디야?\", \"여기서 쓸 매장 길 알려 줘\"처럼 매장 위치나 길을 물을 때\n"
            "- GiftsUsableHere 결과의 쿠폰 브랜드로 가까운 매장을 더 보여 달라고 할 때\n\n"
            "# 호출하지 않음\n"
            "- 동네를 말하지 않았으면 먼저 물음. 위치를 추측하지 않음\n\n"
            "# 결과 다루기\n"
            "- text 를 그대로 보여 주고 매장마다 route_link(길찾기)와 map_link(지도)를 함께 보여 줌\n"
            "- plan 이 \"지도 링크\"면 map_links 의 검색 링크를 보여 줌"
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
            "받은 쿠폰을 만료가 가까운 순서로 정리하고, 쿠폰마다 만료 7일 전 알림 일정 링크(구글 캘린더)를 만듭니다. "
            "링크를 저장하면 내 캘린더가 쿠폰함이 되어 잊지 않게 알려 줍니다. 이미 지난 쿠폰은 돌려받을 금액을 냅니다.\n\n"
            "# 언제 호출\n"
            "- \"기프티콘 정리해 줘\", \"받은 쿠폰 잊지 않게 해 줘\", 선물함 캡처나 기프티콘 사진을 여러 장 올렸을 때\n\n"
            "# 호출하지 않음\n"
            "- 쓸 날과 동네를 정하는 일은 PlanGiftUse, 지금 동네에서 쓸 쿠폰은 GiftsUsableHere\n\n"
            "# 입력\n"
            "- gifts: 사용자가 말하거나 사진에서 읽은 쿠폰(브랜드·상품명·유효기간·금액). 바코드와 쿠폰 번호는 넣지 않음\n\n"
            "# 결과\n"
            "- text 를 그대로 보여 주고 rows 마다 calendar_link 를 함께 보여 줌. 저장은 사용자가 링크에서 누름"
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
            "쿠폰 여러 장을 한 동네에서 한 번에 쓰는 코스를 짭니다. 식사 → 카페 → 디저트 → 편의점 순서로, "
            "앞 매장에서 가장 가까운 매장을 골라 잇고 걸어서 몇 분, 시작 시각을 주면 도착 시각, 카카오맵 경유 도보 길찾기 링크 하나를 냅니다.\n\n"
            "# 언제 호출\n"
            "- \"홍대에서 쿠폰 다 쓰는 데이트 코스 짜 줘\", \"성수에서 오후에 쿠폰 몰아서 쓰고 싶어\"\n\n"
            "# 호출하지 않음\n"
            "- 쿠폰이 한 장이면 FindNearbyStores, 날짜를 정하는 일은 PlanGiftUse\n\n"
            "# 입력\n"
            "1. here: 사용자가 말한 동네·역\n"
            "2. gifts: 쓸 쿠폰(브랜드·유효기간 필수)\n"
            "3. start: 시작 시각 HH:MM(말했을 때만)\n\n"
            "# 결과\n"
            "- text 를 그대로 보여 주고 route_link(전체 길찾기)와 stops 마다 store.map_link·route_link 를 함께 보여 줌\n"
            "- 걷는 시간은 어림값이라는 note 를 전함"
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
            "구매 7일 안 전액 환불, 금액권을 조금 더 쓰면 수수료 없이 잔액을 돌려받는 문턱(60%, 1만 원 이하 80%), "
            "교환권 현금 90%와 포인트 100%, 만료 뒤 반환 금액, 연장 버튼이 열리는 날을 함께 냅니다.\n\n"
            "# 언제 호출\n"
            "- \"이 쿠폰 안 쓸 것 같은데 어떻게 해?\", \"금액권 잔액 남았는데 환불하는 게 나아?\", \"연장할까 환불할까?\"\n\n"
            "# 호출하지 않음\n"
            "- 신청하는 순서만 물으면 GuideExtendOrRefund, 만료 뒤 금액만 물으면 CalcExpiredGiftRefund\n\n"
            "# 입력\n"
            "- amount_type: 금액권(얼마짜리 상품권) 또는 교환권(메뉴 하나). price·balance·expires·purchased·kind 는 아는 것만\n\n"
            "# 결과\n"
            "- text 를 그대로 보여 줌. 발행사 약관이 먼저라는 note 를 전함"
        ),
        "inputSchema": {"type": "object",
                        "properties": {"today": _TODAY,
                                       "amount_type": {"type": "string", "enum": ["금액권", "교환권"]},
                                       "price": {"type": "integer", "description": "상품권 금액(원)"},
                                       "balance": {"type": "integer", "description": "금액권 남은 잔액(원)"},
                                       "expires": {"type": "string", "description": "유효기간 마지막 날(모르면 넣지 않음)"},
                                       "purchased": {"type": "string", "description": "구매일(모르면 넣지 않음)"},
                                       "self_bought": {"type": "boolean", "description": "직접 산 쿠폰이면 true, 선물로 받았으면 false"},
                                       "kind": _GIFT["properties"]["kind"]},
                        "required": ["today"]},
        "annotations": _RO,
    },
    {
        "name": "HelpAtCounter",
        "title": "매장에서 쿠폰을 거절당했을 때",
        "description": P + (
            "매장에서 쿠폰 사용을 거절당하거나 추가 요금을 요구받았을 때 표준약관 조문 원문, 매장에 정중하게 할 말, 그래도 안 될 때의 다음 행동을 돌려줍니다.\n\n"
            "# 언제 호출\n"
            "- \"할인 중이라 쿠폰 안 된대\", \"가격 올라서 차액 내래\", \"품절이래\", \"잔액이 사라졌어\", \"현금영수증 안 해 준대\", "
            "\"이 매장은 안 된대\", \"추가 요금 내래\", \"돈 더 내고 다른 메뉴로 바꿀 수 있어?\"\n\n"
            "# 호출하지 않음\n"
            "- 환불 금액·신청 순서는 CompareKeepOrRefund·GuideExtendOrRefund\n\n"
            "# 결과\n"
            "- text 를 그대로 보여 주고 law 를 따옴표로 인용. 쿠폰 화면 유의사항이 먼저라는 note 를 전함. 「이 매장 안 됨」이면 FindNearbyStores 로 다른 매장을 찾아 줄 수 있음"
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
            "PlanGiftUse 가 낸 task 들을 할 일 목록 글과 항목마다 구글 캘린더 「일정 추가」 링크로 만듭니다. "
            "링크를 누르면 사용자 캘린더의 일정 추가 화면이 열리고 저장은 사용자가 직접 합니다. 대신 등록하지 않습니다.\n\n"
            "# 언제 호출\n"
            "- PlanGiftUse 결과를 보고 \"캘린더에 넣어 줘\", \"할 일로 정리해 줘\"라고 할 때\n\n"
            "# 호출하지 않음\n"
            "- 사용자가 원하지 않았을 때\n\n"
            "# 결과 다루기\n"
            "- text 를 그대로 보여 주고 항목마다 calendar_link 를 함께 보여 줌. 저장은 사용자가 링크에서 누른다는 note 를 전함"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array", "items": {
                "type": "object",
                "properties": {"content": {"type": "string"}, "due": {"type": "string", "description": "날짜(YYYY-MM-DD)"},
                               "time": {"type": "string", "description": "task 에 있으면 그대로(시작 시각 HH:MM)"},
                               "end": {"type": "string", "description": "task 에 있으면 그대로(끝 시각 HH:MM)"},
                               "place": {"type": "string", "description": "task 에 있으면 그대로(캘린더 장소 칸)"},
                               "link": {"type": "string", "description": "task 에 있으면 그대로(길찾기 링크, 캘린더 설명 칸)"}},
                "required": ["content", "due"]},
                "description": "PlanGiftUse 결과 rows 의 task 가운데 사용자가 고른 것"}},
            "required": ["tasks"],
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
    stores = dict(stores or {})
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


def call_tool(name: str, args: dict) -> dict:
    args = args or {}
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
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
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

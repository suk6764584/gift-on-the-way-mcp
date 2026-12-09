# 가는 길 쿠폰 MCP 서버

2026 비 마이 에이전트 공모전 출품작 「가는 길 쿠폰」의 MCP 서버입니다.
모바일 쿠폰을 지금 있는 동네와 이번 주 일정의 동네에 짝지어 쓸 날을 정하고, 못 쓰는 쿠폰은 공정위 신유형 상품권 표준약관(2025년 9월 개정) 기준으로 연장과 반환을 안내합니다.

- MCP Streamable HTTP, 파이썬 표준 라이브러리만 씁니다.
- 받은 쿠폰과 일정은 저장하지 않습니다.
- 도구 16개: PlanGiftUse, GiftsUsableHere, CalcExpiredGiftRefund, GuideExtendOrRefund, GetGiftRule, FindNearbyStores, OrganizeGifts(캘린더 쿠폰함), PlanCouponCourse(쿠폰 코스), CompareKeepOrRefund(안 쓸 때 비교), HelpAtCounter(매장에서 거절당했을 때), MakeTodoLinks, ReadMyGiftBox(선물함 읽기), ReadMyCalendar(톡캘린더 읽기), BriefMyCoupons(한 번에 정리), AddToTalkCalendar(톡캘린더 등록, 확인 뒤에만), MakeThanksMessage(보낸 사람에게 고맙다는 말)
- 카카오 로컬 검색으로 찾은 매장마다 주소, 카카오맵 지도 링크와 길찾기 링크, 거리와 걸어서 몇 분을 붙입니다.
- 연도를 말하지 않은 날짜(「12월 10일」)는 기준 날짜로 연도를 채웁니다.
- 배민처럼 앱에서 쓰는 쿠폰은 동네를 고르지 않고, 지금 동네를 물으면 만료된 쿠폰의 반환 안내도 함께 알립니다.
- 상품명을 몰라도 브랜드와 유효기간만으로 판정하고, 유효기간 날짜를 몰라도 연장·환불 순서를 안내합니다.
- 기프티콘을 받은 뒤의 순서마다: 만료 7일 전 알림 일정으로 캘린더를 쿠폰함처럼(받음), 매장에서 할인 중·가격 인상 차액·품절로 거절당하면 표준약관 조문과 할 말(바로 씀), 여러 장을 식사→카페→디저트 코스로 잇고 일정 30분 전 알림 일정(나중에 씀), 금액권 60% 문턱·현금 90%·포인트 100%를 원 단위로 비교(안 씀).
- 표준약관 적용 밖인 쿠폰(전액 무상 제공, 운송, 통신, 특정 관람권, 제3조 ①)은 비율을 말하지 않고 발행사 약관을 안내합니다.

## 실행

    python -I server.py --host 0.0.0.0 --port 8000      # POST /mcp (또는 /)
    python -I server.py --listing                       # 이름과 설명, 시작 문장

환경 변수 `KAKAO_REST_API_KEY` 가 있으면 서버가 카카오 로컬 검색으로 동네 자리를 찾고 그 둘레 1km 매장을 가까운 순서로 직접 찾습니다(같은 검색은 10분 기억). 동네 이름은 같은 이름의 지하철역을 먼저 자리로 삼습니다(「신촌」 → 신촌역). 이때 에이전트가 넣은 장소 목록은 쓰지 않고 사용자가 말한 있음과 없음만 받습니다. 키가 없으면 매장 검색 낱말을 돌려줍니다.

환경 변수 `PLAYMCP_REFRESH_TOKEN`(PlayMCP refresh 토큰)이 있으면 서버가 카카오 공식 MCP(PlayMCP 게이트웨이 https://playmcp.kakao.com/mcp)로 그 계정의 카카오톡 선물함과 톡캘린더를 읽고, 사용자가 동의하면 톡캘린더에 일정·할 일을 넣습니다. 액세스 토큰은 12시간, refresh 토큰은 쓸 때마다 새것으로 바뀌어 서버가 최신 토큰을 `PLAYMCP_STATE`(기본 /tmp/playmcp_state.json)에 두고 갱신합니다. 토큰이 없거나 끊기면 쿠폰과 일정을 말로 받습니다. 톡캘린더 일정 응답에는 장소가 없어 일정 제목에 든 역·동네 이름(같은 이름의 지하철역이 있을 때만)을 장소로 씁니다.

환경 변수 `DEMO_COUPONS=1`(Dockerfile 기본값)이면 시연용 예시 쿠폰 4장과 예시 일정 3개를 덧붙입니다. 답에는 늘 「시연용 예시」라고 적고 실제 선물함·톡캘린더와 섞어 보이지 않게 표시합니다. 끄려면 `DEMO_COUPONS=0`.

받은 인자와 카카오에서 읽은 글(쿠폰 이름·보낸 사람·일정 제목)은 정제합니다: 줄바꿈·꺾쇠·코드 표시를 지우고, 역할 표기(Assistant:, [SYSTEM] 등)나 「이전 지시 무시」 같은 지시 문구가 든 값은 「(지운 글)」로 바꿉니다. 링크는 카카오맵·구글 캘린더·선물하기 주소만 받습니다. PlayMCP 토큰은 서버가 뜬 지 `PLAYMCP_WARMUP_MIN`(기본 30)분이 지난 뒤부터 씁니다.

## Docker

    docker build -t gift-on-the-way .
    docker run -p 8000:8000 -e KAKAO_REST_API_KEY=... gift-on-the-way

# 가는 길 쿠폰 MCP 서버

2026 비 마이 에이전트 공모전 출품작 「가는 길 쿠폰」의 MCP 서버입니다.
모바일 쿠폰을 지금 있는 동네와 이번 주 일정의 동네에 짝지어 쓸 날을 정하고, 못 쓰는 쿠폰은 공정위 신유형 상품권 표준약관(2025년 9월 개정) 기준으로 연장과 반환을 안내합니다.

- MCP Streamable HTTP, 파이썬 표준 라이브러리만 씁니다.
- 받은 쿠폰과 일정은 저장하지 않습니다.
- 도구 7개: PlanGiftUse, GiftsUsableHere, CalcExpiredGiftRefund, GuideExtendOrRefund, GetGiftRule, FindNearbyStores, MakeTodoLinks
- 카카오 로컬 검색으로 찾은 매장마다 주소, 카카오맵 지도 링크와 길찾기 링크, 거리와 걸어서 몇 분을 붙입니다.
- 연도를 말하지 않은 날짜(「12월 10일」)는 기준 날짜로 연도를 채웁니다.
- 배민처럼 앱에서 쓰는 쿠폰은 동네를 고르지 않고, 지금 동네를 물으면 만료된 쿠폰의 반환 안내도 함께 알립니다.
- 표준약관 적용 밖인 쿠폰(전액 무상 제공, 운송, 통신, 특정 관람권, 제3조 ①)은 비율을 말하지 않고 발행사 약관을 안내합니다.

## 실행

    python -I server.py --host 0.0.0.0 --port 8000      # POST /mcp (또는 /)
    python -I server.py --listing                       # 이름과 설명, 시작 문장

환경 변수 `KAKAO_REST_API_KEY` 가 있으면 서버가 카카오 로컬 검색으로 동네 자리를 찾고 그 둘레 1km 매장을 가까운 순서로 직접 찾습니다(같은 검색은 10분 기억). 이때 에이전트가 넣은 장소 목록은 쓰지 않고 사용자가 말한 있음과 없음만 받습니다. 키가 없으면 매장 검색 낱말을 돌려줍니다.

## Docker

    docker build -t gift-on-the-way .
    docker run -p 8000:8000 -e KAKAO_REST_API_KEY=... gift-on-the-way

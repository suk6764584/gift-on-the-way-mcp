# 가는 길 쿠폰 MCP 서버 — Be My Agent 빌더 「Git 소스 빌드」용. 파이썬 표준 라이브러리만 써서 설치할 패키지가 없다.
# 빌더 등록 창: 컨테이너 포트 8000, 시크릿 KAKAO_REST_API_KEY(없으면 매장 검색을 에이전트에게 넘김)
# 시크릿 PLAYMCP_REFRESH_TOKEN(시연 계정 PlayMCP refresh 토큰, 없으면 선물함·톡캘린더를 말로 받음)
FROM python:3.12-slim
WORKDIR /app
COPY server.py rules.py guide.py kakao_local.py life.py playmcp.py ./
# 시연용 예시 쿠폰 넷을 선물함 쿠폰에 덧붙임(답에 「시연용 예시」 표시, 빌더 환경 변수 DEMO_COUPONS=0 이면 끔)
ENV DEMO_COUPONS=1
EXPOSE 8000
CMD ["python", "-I", "server.py", "--host", "0.0.0.0", "--port", "8000"]

# Marketing Agent Production v3

LangGraph + FastAPI + Supabase/Postgres 메모리 + Tavily Web Search + Evidence Grading 기반의 **운영형 마케팅 에이전트** 프로젝트입니다.

이 버전은 Colab용이 아닙니다. 로컬 개발, API 서버 실행, Supabase/Postgres 운영 배포를 기준으로 구성했습니다.

---

### 가져온 장점

- 제품 단위 `PDP 추출`
- 최신 리뷰 100건 기반 `review_analyze`
- 내부 DB가 실패했을 때 웹 검색 fallback
- 최종 답변에서 근거 출처 구분

### 보완한 약점

- “리뷰수가 많다”와 “리뷰수가 늘었다”를 엄격히 구분
- 구매수/판매량 직접 데이터가 없으면 단정 금지
- 웹 검색 기반 정보는 내부 DB 계산값처럼 표현 금지
- 모든 핵심 claim에 Evidence Level 부여
- tracing, request_id, tool_run, agent_run 기록 구조 추가
- 메모리 저장소를 Supabase/Postgres로 운영 가능하게 구성

---

## 1. 전체 구조

```text
marketing-agent-prod-v3/
  marketing_agent/
    api/
      main.py                    # FastAPI app 생성
      middleware.py              # request_id / latency tracing middleware
      schemas.py                 # API request/response schema
      routers/                   # FastAPI router 폴더
        analyze.py               # POST /analyze
        memory.py                # POST /memory, POST /memory/search
        health.py                # GET /health

    agent/
      graph.py                   # LangGraph StateGraph 구성 및 run_agent
      nodes.py                   # LangGraph node 구현
      state.py                   # AgentState TypedDict
      routing/                   # LangGraph conditional routing 폴더
        decisions.py             # route_after_commerce, route_after_critic
        planner_rules.py         # 질문 기반 task planner rules

    config.py                    # .env 기반 설정
    db.py                        # SQLAlchemy engine/session/create_all
    models.py                    # 전체 DB 모델
    tools.py                     # Commerce/PDP/Review/Web/Metrics tool
    context.py                   # EvidenceLedger, ContextPack, MemoryStore
    services.py                  # ReportRenderer, CriticService
    tracing.py                   # trace_span, optional Langfuse wrapper
    llm.py                       # OpenAI adapter, optional deterministic fallback

  scripts/
    seed_sample_data.py          # 로컬 샘플 데이터 생성
    run_cli.py                   # CLI로 agent 실행
    add_memory.py                # CLI로 memory 추가

  sql/
    init_supabase.sql            # Supabase/Postgres pgvector 초기화 SQL

  tests/
    test_critic.py
    test_context.py
    test_routes.py

  .env.example
  pyproject.toml
  requirements.txt
  docker-compose.yml
  Dockerfile
  Makefile
```

라우터는 두 종류로 분리했습니다.

```text
FastAPI 라우터:
marketing_agent/api/routers/

LangGraph conditional 라우팅:
marketing_agent/agent/routing/
```

이렇게 나눈 이유는 API 엔드포인트 라우팅과 에이전트 내부 노드 라우팅의 책임이 다르기 때문입니다.

---

## 2. 핵심 실행 흐름

```text
HTTP /analyze
  ↓
RequestTracingMiddleware
  - request_id 생성
  - latency 기록
  ↓
LangGraph run_agent
  ↓
start_run
  - agent_runs row 생성
  ↓
load_memory
  - Supabase/Postgres/SQLite에서 user/project memory 검색
  ↓
intent
  - 브랜드, 카테고리, 기간, intent 추출
  ↓
planner
  - 질문을 task로 분해
  ↓
commerce
  - 내부 DB에서 리뷰 증가량, 랭킹 개선폭, 프로모션 이벤트 계산
  ↓
route_after_commerce
  ├─ 후보 있음 → metrics
  └─ 후보 없음/실패 → web_search fallback
  ↓
metrics
  - 브랜드별 commerce_promo / commerce_signal 집계
  ↓
deep_dive
  - 후보별 pdp_extract
  - 후보별 review_analyze
  ↓
evidence_guard
  - A/B/C/D/E 근거 등급 정리
  - 구매수 직접 확인 불가 같은 한계 추가
  ↓
context_pack
  - synthesis에 넣을 컨텍스트 압축
  ↓
synthesize
  - LLM 또는 deterministic renderer로 리포트 생성
  ↓
critic
  - 구매수/판매량/전환율 과장 표현 검수
  ↓
persist_final
  - final answer, warnings, evidence_items 저장
```

---

## 3. Evidence Level 정의

| 등급 | 의미 | 예시 |
|---|---|---|
| A | 내부 DB 시계열 직접 계산 | 리뷰 증가량 +446건, 랭킹 46계단 개선 |
| B | PDP/리뷰 도구 직접 추출 | 최신 100건 리뷰 분석, PDP USP 추출 |
| C | 웹 검색/외부 자료 기반 | Tavily 검색 결과, 뉴스/블로그/SNS |
| D | 분석가/LLM 해석 | “브러쉬 증정이 사용 편의성을 높였을 가능성” |
| E | 확인 불가/한계 | 구매수 직접 확인 불가 |

중요한 규칙:

```text
구매수/판매량 DB가 없으면 “구매수가 늘었다”라고 말하지 않습니다.
review_count 시계열이 없으면 “리뷰가 늘었다”라고 말하지 않습니다.
review_analyze가 최신 100건이면 “최신 100건 분석”이라고 말합니다.
```

---

## 4. 로컬에서 실행하기: uv 기준

### 4.1 ZIP 압축 해제

```bash
unzip marketing_agent_prod_v3.zip
cd marketing-agent-prod-v3
```

Windows PowerShell:

```powershell
Expand-Archive .\marketing_agent_prod_v3.zip -DestinationPath .
cd .\marketing-agent-prod-v3
```

---

### 4.2 uv 설치 확인

```bash
uv --version
```

없으면 설치합니다.

macOS/Linux:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

설치 후 터미널을 다시 열어주세요.

---

### 4.3 가상환경 생성 및 의존성 설치

```bash
uv venv
source .venv/bin/activate
uv pip install -e .
```

Windows PowerShell:

```powershell
uv venv
.venv\Scripts\Activate.ps1
uv pip install -e .
```

PowerShell에서 activate 오류가 나면:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.venv\Scripts\Activate.ps1
```

---

### 4.4 .env 만들기

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

로컬 샘플 실행만 할 때는 기본값으로 충분합니다.

```env
DATABASE_URL=sqlite:///./data/marketing_agent.sqlite
WEB_SEARCH_PROVIDER=static
TRACING_PROVIDER=log
```

LLM 합성을 쓰려면:

```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

Tavily 웹 검색을 쓰려면:

```env
WEB_SEARCH_PROVIDER=tavily
TAVILY_API_KEY=tvly-...
```

---

### 4.5 샘플 데이터 생성

```bash
uv run python scripts/seed_sample_data.py --db-path ./data/marketing_agent.sqlite --reset
```

생성되는 샘플 데이터:

- 웨이크메이크 소프트 블러링 아이 팔레트
- 퓌 립앤치크 블러리 푸딩팟
- 롬앤 더 쥬시 래스팅 틴트
- 컬러그램 누디 블러 스틱

각 제품에 대해 아래 데이터가 생성됩니다.

```text
products
pdp_snapshots
price_snapshots
rank_snapshots
review_count_snapshots
promotion_events
reviews
```

---

### 4.6 CLI 실행

```bash
uv run python scripts/run_cli.py \
  --query "올리브영 플랫폼 색조 카테고리에서 최근에 특전이나 기획전을 잘해서 리뷰수가 늘거나 구매수가 늘어나는 케이스들을 나열해주고 공통점을 알려줘"
```

기대 흐름:

```text
commerce_db_query
→ marketing_activity_metrics
→ pdp_extract
→ review_analyze
→ evidence_guard
→ context_pack
→ synthesis
→ critic
```

---

### 4.7 API 서버 실행

```bash
uv run uvicorn marketing_agent.api.main:app --host 0.0.0.0 --port 8000 --reload
```

브라우저:

```text
http://localhost:8000/docs
```

Health check:

```bash
curl http://localhost:8000/health
```

분석 요청:

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "query":"올리브영 색조 카테고리에서 특전 잘한 사례와 공통점을 알려줘",
    "session_id":"local-session",
    "user_id":"local-user",
    "project_id":"oliveyoung-demo"
  }'
```

Windows PowerShell:

```powershell
Invoke-RestMethod `
  -Uri "http://localhost:8000/analyze" `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"query":"올리브영 색조 카테고리에서 특전 잘한 사례와 공통점을 알려줘","session_id":"local-session","user_id":"local-user","project_id":"oliveyoung-demo"}'
```

---

## 5. 메모리 사용법

### 5.1 CLI로 메모리 추가

```bash
uv run python scripts/add_memory.py \
  --user-id local-user \
  --project-id oliveyoung-demo \
  --type report_preference \
  --content "사용자는 표, 근거 등급, 확인 불가 항목이 포함된 리포트 형식을 선호한다." \
  --importance 5
```

이후 `/analyze` 요청 시 `load_memory` 노드가 관련 메모리를 검색해 context pack에 넣습니다.

### 5.2 API로 메모리 추가

```bash
curl -X POST http://localhost:8000/memory \
  -H "Content-Type: application/json" \
  -d '{
    "user_id":"local-user",
    "project_id":"oliveyoung-demo",
    "memory_type":"report_preference",
    "content":"사용자는 결론 먼저, 이후 근거 표를 선호한다.",
    "importance":5
  }'
```

### 5.3 메모리 검색

```bash
curl -X POST http://localhost:8000/memory/search \
  -H "Content-Type: application/json" \
  -d '{
    "query":"리포트 형식 선호",
    "user_id":"local-user",
    "project_id":"oliveyoung-demo",
    "limit":5
  }'
```

---

## 6. Supabase/Postgres로 운영하기

SQLite는 로컬 개발용입니다. 실제 운영은 Supabase Postgres 또는 일반 Postgres로 가는 것을 권장합니다.

### 6.1 Supabase에서 해야 할 일

1. Supabase 프로젝트 생성
2. Project Settings → Database → Connection string 확인
3. `.env`의 `DATABASE_URL` 변경
4. SQL Editor에서 `sql/init_supabase.sql` 실행

`.env` 예시:

```env
DATABASE_URL=postgresql+psycopg://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres
```

주의:

Supabase가 주는 URL이 `postgresql://`이면 이 코드가 내부적으로 `postgresql+psycopg://`로 바꿔서 SQLAlchemy에 전달합니다.

---

### 6.2 pgvector는 어디에 쓰나?

`pgvector`는 Storage가 아니라 **Postgres DB extension**입니다.

```text
Supabase Postgres + pgvector
→ user/project memory embedding 저장 및 유사도 검색

Supabase Storage / S3 / R2
→ 원본 HTML, 이미지, CSV, PDF 같은 파일 저장
```

현재 Python ORM은 로컬 호환성을 위해 `memory_items.embedding_json`에도 임베딩을 저장합니다. 운영에서 벡터 검색을 강하게 쓰려면 `sql/init_supabase.sql`의 `memory_embeddings` 테이블로 dual-write하도록 확장하면 됩니다.

---

## 7. Tavily Web Search 설정

이 프로젝트에서 `Web Search Tool`은 특정 API가 아니라 **외부 검색 어댑터 자리**입니다.

현재 구현:

```text
WEB_SEARCH_PROVIDER=static  → 로컬 샘플 검색 결과
WEB_SEARCH_PROVIDER=tavily  → Tavily API 사용
```

Tavily 사용:

```env
WEB_SEARCH_PROVIDER=tavily
TAVILY_API_KEY=tvly-...
```

설치되어 있는 `tavily-python` SDK를 사용합니다.

운영 권장:

```text
1단계: Tavily만 사용
2단계: 국내 자료가 부족하면 Naver Search API provider 추가
3단계: 자주 쓰는 URL은 자체 인덱스 + pgvector로 전환
```

웹 검색 근거는 항상 Evidence Level C로 처리됩니다.

---

## 8. LangSmith / Langfuse 설정

### 8.1 LangSmith

LangGraph 디버깅에는 LangSmith가 편합니다.

`.env`:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_...
LANGCHAIN_PROJECT=marketing-agent-prod
```

LangGraph/LangChain 쪽 trace를 확인할 때 유용합니다.

### 8.2 Langfuse

Langfuse를 쓰려면:

```env
TRACING_PROVIDER=langfuse
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_HOST=https://cloud.langfuse.com
```

현재 `tracing.py`는 Langfuse가 있으면 optional span을 생성합니다. 없으면 log tracing으로 fallback합니다.

역할 구분:

```text
Supabase/Postgres = 메모리, 근거, 리포트, agent_runs, tool_runs 저장
LangSmith/Langfuse = tracing, latency, token, prompt/eval 디버깅
```

LangSmith/Langfuse를 메모리 DB처럼 쓰지 마세요.

---

## 9. Docker로 실행하기

로컬 Postgres + pgvector까지 같이 띄우려면:

```bash
docker compose up --build
```

API:

```text
http://localhost:8000/docs
```

별도 터미널에서 샘플 데이터를 Postgres에 넣으려면 컨테이너 내부 또는 로컬 환경변수를 Postgres URL로 설정하고 seed를 실행합니다.

```bash
export DATABASE_URL="postgresql+psycopg://marketing:marketing@localhost:5432/marketing_agent"
uv run python scripts/seed_sample_data.py --reset
```

---

## 10. Makefile 사용

```bash
make install
make seed
make cli
make api
make test
```

---

## 11. 실제 운영으로 붙일 때 교체할 부분

현재 코드는 운영 구조를 가진 샘플 구현입니다. 실제 데이터에 붙일 때는 아래를 교체하세요.

### 11.1 CommerceDBTool

현재:

```text
샘플 DB의 products, rank_snapshots, review_count_snapshots 사용
```

운영:

```text
Supabase/Postgres 또는 warehouse에서 실제 올리브영/커머스 스냅샷 조회
```

### 11.2 PDPExtractTool

현재:

```text
pdp_snapshots 테이블에서 최신 PDP 스냅샷 조회
```

운영:

```text
실제 PDP crawler/parser가 pdp_snapshots에 저장
또는 실시간 URL parser로 교체
```

### 11.3 ReviewAnalyzeTool

현재:

```text
reviews 테이블의 최신 N건 룰 기반 키워드 분석
```

운영:

```text
리뷰 crawler/API → reviews 저장
LLM 기반 키워드 클러스터링 및 대표 리뷰 선정
```

### 11.4 WebSearchFallbackTool

현재:

```text
static 또는 Tavily
```

운영:

```text
Tavily + Naver Search + 자체 검색 인덱스 조합 권장
```

### 11.5 ReportRenderer

현재:

```text
OPENAI_API_KEY 있으면 LLM synthesis
없으면 deterministic template renderer
```

운영:

```text
LLM synthesis 사용
단 Evidence Guard / Critic은 유지
```

---

## 12. DB 테이블 요약

| 테이블 | 역할 |
|---|---|
| products | 상품 기본 정보 |
| pdp_snapshots | PDP 공식 문구, USP, 가격, 특전 |
| price_snapshots | 가격/할인율 시계열 |
| rank_snapshots | 랭킹 시계열 |
| review_count_snapshots | 리뷰 수/평점 시계열 |
| reviews | 리뷰 원문/별점/작성일 |
| promotion_events | 오특/단독기획/증정품/어워즈 이벤트 |
| agent_runs | 에이전트 실행 단위 |
| tool_runs | 도구 실행 단위 |
| evidence_items | 최종 claim 근거 원장 |
| memory_items | 사용자/프로젝트 메모리 |

---

## 13. 왜 Context Pack을 따로 만들었나?

LLM에 모든 tool 결과를 그대로 넣으면 다음 문제가 생깁니다.

```text
- 토큰 낭비
- 오래된 근거와 최신 근거 혼합
- 내부 DB와 웹 검색 근거 구분 실패
- 확인 불가 항목 누락
```

그래서 `ContextPackBuilder`가 아래 순서로 압축합니다.

```text
1. user_query
2. retrieved_memories
3. Evidence A
4. Evidence B
5. Evidence C
6. Evidence D
7. Evidence E / warnings
8. compact tool summaries
```

즉, Context Engineering의 핵심은 **무엇을 넣을지보다 무엇을 빼고 어떤 우선순위로 넣을지**입니다.

---

## 14. 운영에서 꼭 지켜야 할 표현 규칙

금지:

```text
구매수가 늘었다
판매량이 상승했다
구매 전환이 증가했다
리뷰가 급증했다
```

직접 데이터가 있을 때만 허용:

```text
리뷰 증가량은 +446건입니다. [A]
랭킹은 58위에서 12위로 개선됐습니다. [A]
```

직접 구매수 데이터가 없을 때 권장 표현:

```text
구매수는 직접 확인되지 않았습니다.
다만 리뷰 증가량, 랭킹 개선폭, 최신 리뷰 내 긍정 반응을 종합하면 구매 증가 가능성을 시사하는 신호는 확인됩니다.
```

---

## 15. 빠른 시작 명령어 전체 모음

macOS/Linux:

```bash
unzip marketing_agent_prod_v3.zip
cd marketing-agent-prod-v3

uv venv
source .venv/bin/activate
uv pip install -e .

cp .env.example .env

uv run python scripts/seed_sample_data.py --db-path ./data/marketing_agent.sqlite --reset

uv run python scripts/run_cli.py \
  --query "올리브영 플랫폼 색조 카테고리에서 최근에 특전이나 기획전을 잘해서 리뷰수가 늘거나 구매수가 늘어나는 케이스들을 나열해주고 공통점을 알려줘"

uv run uvicorn marketing_agent.api.main:app --host 0.0.0.0 --port 8000 --reload
```

Windows PowerShell:

```powershell
Expand-Archive .\marketing_agent_prod_v3.zip -DestinationPath .
cd .\marketing-agent-prod-v3

uv venv
.venv\Scripts\Activate.ps1
uv pip install -e .

Copy-Item .env.example .env

uv run python scripts/seed_sample_data.py --db-path ./data/marketing_agent.sqlite --reset

uv run python scripts/run_cli.py --query "올리브영 플랫폼 색조 카테고리에서 최근에 특전이나 기획전을 잘해서 리뷰수가 늘거나 구매수가 늘어나는 케이스들을 나열해주고 공통점을 알려줘"

uv run uvicorn marketing_agent.api.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 16. 테스트

```bash
uv run pytest -q
```

---

## 17. 다음 개발 우선순위

1. 실제 PDP crawler/parser 연결
2. 실제 리뷰 crawler/API 연결
3. Supabase pgvector semantic memory dual-write
4. Tavily + Naver Search provider 조합
5. LangSmith/Langfuse eval dataset 구축
6. ReportRenderer를 LLM 기반으로 고도화
7. Human review workflow 추가
8. 관리자 UI에서 agent_runs/tool_runs/evidence_items 조회


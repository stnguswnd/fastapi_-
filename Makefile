.PHONY: install seed cli api test docker-up

install:
	uv venv
	uv pip install -e .

seed:
	uv run python scripts/seed_sample_data.py --db-path ./data/marketing_agent.sqlite --reset

cli:
	uv run python scripts/run_cli.py --query "올리브영 플랫폼 색조 카테고리에서 최근에 특전이나 기획전을 잘해서 리뷰수가 늘거나 구매수가 늘어나는 케이스들을 나열해주고 공통점을 알려줘"

api:
	uv run uvicorn marketing_agent.api.main:app --host 0.0.0.0 --port 8000 --reload

test:
	uv run pytest -q

docker-up:
	docker compose up --build

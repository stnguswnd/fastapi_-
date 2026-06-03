FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements.txt && pip install --no-cache-dir -e .
EXPOSE 8000
CMD ["uvicorn", "marketing_agent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

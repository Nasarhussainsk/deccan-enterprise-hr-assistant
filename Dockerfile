FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN pip install --no-cache-dir uv==0.13.9
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
ENV UV_PROJECT_ENVIRONMENT=/app/.venv
RUN uv sync --frozen --no-dev
ENV PATH="/app/.venv/bin:${PATH}"
RUN python -c "import numpy as np, pyarrow as pa; assert pa.table({'values': np.asarray([1, 2, 3], dtype=np.int64)}).to_pylist() == [{'values': 1}, {'values': 2}, {'values': 3}]"
COPY data ./data
EXPOSE 8000 8501
CMD ["uvicorn", "hr_assistant.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 HF_HOME=/state/models
WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt
RUN useradd --uid 10001 app && mkdir -p /state && chown app /state
COPY app ./app
USER app
CMD ["uvicorn", "app.main:api", "--host", "0.0.0.0", "--port", "8602", "--no-access-log"]

FROM python:3.13-slim

# Stdlib only: no pip step, so the build cannot fail on a package index.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY data/ data/
COPY coder/ coder/

ENTRYPOINT ["python", "-m", "coder"]

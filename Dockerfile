FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# Optional sentence encoder (DECISIONS #19). Both steps may fail without
# failing the build: the coder then warns once and runs stdlib only.
# The "ca" secret is for local builds behind a TLS-inspecting proxy only.
COPY requirements-enc.txt .
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install --no-cache-dir --no-deps -r requirements-enc.txt || echo "encoder packages not installed"

COPY data/ data/
COPY coder/ coder/
COPY scripts/build_vectors.py scripts/
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi; \
    python scripts/build_vectors.py enc --fetch fp32 || { echo "encoder not built"; rm -rf enc; }

ENTRYPOINT ["python", "-m", "coder"]

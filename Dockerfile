FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ORCH_OFFLINE=true

WORKDIR /app

# Install runtime dependencies
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY code/requirements.txt ./code/requirements.txt
RUN pip install --no-cache-dir -r code/requirements.txt && \
    pip install --no-cache-dir -e . --no-deps

# Copy configs, prompts, scripts, and demo fixtures
COPY configs/ ./configs/
COPY challenge/current/contract.toml ./challenge/current/contract.toml
COPY examples/ ./examples/
COPY code/main.py ./code/main.py
COPY code/configs/ ./code/configs/
COPY code/src/ ./code/src/
COPY code/evaluation/ ./code/evaluation/

CMD ["python", "-m", "claim_orchestrator", "run-claims", "--contract", "challenge/current/contract.toml", "--offline"]

FROM ollama/ollama:0.40.22 AS engine
FROM python:3.12-slim-bookworm
COPY --from=engine /usr/bin/ollama /usr/bin/ollama
COPY --from=engine /usr/lib/ollama/ /usr/lib/ollama/
ENV OLLAMA_HOST=127.0.0.1:11439 OLLAMA_NO_CLOUD=1 OLLAMA_MODELS=/models \
    OLLAMA_NOPRUNE=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=2048 \
    HOME=/tmp/private PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY python_app/jurisdictions.py python_app/documents.py python_app/app.py python_app/privacy.py python_app/refund.py python_app/local_model.py container/worker.py ./
USER 65532:65532
ENTRYPOINT ["python3","-B","worker.py"]

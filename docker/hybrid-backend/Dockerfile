FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HESABIX_ENV_FILE=/dev/null
WORKDIR /arc/hesabixAPI
COPY hesabixAPI/pyproject.toml hesabixAPI/README.md ./
COPY hesabixAPI/app ./app
COPY hesabixAPI/adapters ./adapters
COPY hesabixAPI/arc_staging_connector_readonly.py hesabixAPI/arc_staging_api_preflight.py hesabixAPI/arc_staging_blob_preflight.py ./
COPY docker/hybrid-backend/entrypoint.py ./arc_hybrid_entrypoint.py
RUN pip install --no-cache-dir '.[vercel]' 'websockets==13.1' \
 && python -m compileall -q app adapters arc_*.py \
 && groupadd --gid 10001 arc && useradd --uid 10001 --gid 10001 --no-create-home arc
USER 10001:10001
ENTRYPOINT ["python","arc_hybrid_entrypoint.py"]

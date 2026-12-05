FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HESABIX_ENV_FILE=/dev/null DB_POOL_TIMEOUT=2
WORKDIR /arc/hesabixAPI
COPY hesabixAPI/pyproject.toml hesabixAPI/README.md ./
COPY hesabixAPI/app ./app
COPY hesabixAPI/adapters ./adapters
COPY extraScripts/HesabixTelephonyConnector/app /arc/connector/app
RUN pip install --no-cache-dir . 'websockets==13.1' 'websocket-client>=1.8,<2' \
 && python -m compileall -q app adapters /arc/connector/app \
 && groupadd --gid 10001 arc && useradd --uid 10001 --gid 10001 --no-create-home arc \
 && install -d -m 0700 -o arc -g arc /var/lib/arc-connector
ENV ARC_EDGE_CONNECTOR_ENTRY=/arc/connector/app/main.py HESABIX_COMMAND_STATE_DIR=/var/lib/arc-connector
USER 10001:10001
HEALTHCHECK --interval=15s --timeout=5s --start-period=45s --retries=3 CMD ["python","-m","app.services.telephony.gateway_edge_service","--healthcheck"]
ENTRYPOINT ["python","-m","app.services.telephony.gateway_edge_service"]

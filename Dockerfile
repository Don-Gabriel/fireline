# Fireline in a container: the duty desk with its data, nothing fetched at run time.
#
#   docker build -t fireline .
#   docker run --rm -p 127.0.0.1:8000:8000 -v fireline-record:/record fireline
#
# then open http://localhost:8000. The record of incidents is kept in the volume.
# Optional BuildKit context for unreliable networks, e.g. --build-context wheels=./linux-wheels
FROM scratch AS wheels
FROM python:3.11-slim

# LightGBM uses OpenMP. Rasterio's vector exports also need Expat in the slim image.
RUN apt-get -o Acquire::Retries=4 update && apt-get -o Acquire::Retries=4 install -y --no-install-recommends libgomp1 libexpat1 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-run.txt .
RUN --mount=type=bind,from=wheels,target=/wheels \
    --mount=type=cache,target=/root/.cache/pip \
    if [ -n "$(ls -A /wheels)" ]; then \
        pip install --no-index --find-links=/wheels -r requirements-run.txt; \
    else \
        pip install --timeout 90 --retries 5 -r requirements-run.txt; \
    fi && pip check

COPY fireline fireline
COPY data data
COPY web/out web/out

# Inside a container every browser is "another device", so the desk is shared with whoever can reach the port.
# FIRELINE_OFFLINE stops external requests for weather, satellite reports and hosted text.
ENV FIRELINE_SHARE_DESK=1 \
    FIRELINE_OFFLINE=1 \
    FIRELINE_DB=/record/incidents.sqlite
VOLUME /record
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "fireline.server:app", "--host", "0.0.0.0", "--port", "8000"]

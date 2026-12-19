# Fireline in a container: the duty desk with its data, nothing fetched at run time.
#
#   docker build -t fireline .
#   docker run --rm -p 8000:8000 -v fireline-record:/record fireline
#
# then open http://localhost:8000. The record of incidents is kept in the volume.
FROM python:3.11-slim

# LightGBM needs the OpenMP runtime, which the slim image leaves out.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-run.txt .
RUN pip install --no-cache-dir -r requirements-run.txt

COPY fireline fireline
COPY data data
COPY web/out web/out

# Inside a container every browser is "another device", so the desk is shared with whoever can reach the port.
# FIRELINE_OFFLINE stops the one outward request (today's forecast); remove it to let the desk fetch.
ENV FIRELINE_SHARE_DESK=1 \
    FIRELINE_OFFLINE=1 \
    FIRELINE_DB=/record/incidents.sqlite
VOLUME /record
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "fireline.server:app", "--host", "0.0.0.0", "--port", "8000"]

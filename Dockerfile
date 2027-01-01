# StockSense server: API, analytics and dashboard in one image
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM debian:bookworm-slim AS core
RUN apt-get update && apt-get install -y --no-install-recommends g++ make && rm -rf /var/lib/apt/lists/*
COPY firmware/Makefile /fw/Makefile
COPY firmware/lib /fw/lib
RUN make -C /fw lib

FROM python:3.13-slim-bookworm
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY simulator ./simulator
COPY deploy/init_dynsec.py ./deploy/init_dynsec.py
COPY --from=web /web/dist ./web
COPY --from=core /fw/build/libstocksense_core.so ./core/libstocksense_core.so
ENV SS_WEB_DIR=/app/web SS_DATA_DIR=/data STOCKSENSE_CORE=/app/core/libstocksense_core.so PYTHONUNBUFFERED=1
RUN useradd -r -u 1000 app && mkdir /data && chown app /data
USER app
EXPOSE 8000
# One process on purpose: live updates and the sign-in limit are kept in memory
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

FROM bluenviron/mediamtx:1.21.4 AS media
FROM alpine:3.22
RUN apk add --no-cache python3 py3-pip ffmpeg && \
    python3 -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir paho-mqtt==2.1.0
COPY --from=media /mediamtx /usr/local/bin/mediamtx
WORKDIR /app
COPY launcher.py settings.py ./
COPY doorbell/ /app/doorbell/
COPY solar/ /app/solar/
CMD ["/opt/venv/bin/python", "-u", "/app/launcher.py"]

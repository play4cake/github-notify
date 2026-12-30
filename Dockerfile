FROM docker.io/library/python:3.15-alpine
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY github_notify ./github_notify
# EN: 65534 = nobody. It may write only to /data: the queue, the marks "seen" and the logs.
# RU: 65534 = nobody. Писать может только в /data: очередь, отметки «уже видели» и журналы.
RUN mkdir /data && chown 65534:65534 /data
LABEL org.opencontainers.image.title="github-notify" \
      org.opencontainers.image.description="Telegram messages about your GitHub repositories, Prometheus metrics and a Grafana dashboard" \
      org.opencontainers.image.source="https://github.com/play4cake/github-notify" \
      org.opencontainers.image.licenses="MIT"
USER 65534:65534
VOLUME ["/data"]
EXPOSE 8080/tcp
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 CMD ["python", "-m", "github_notify", "healthcheck"]
ENTRYPOINT ["python", "-m", "github_notify"]
CMD ["run"]

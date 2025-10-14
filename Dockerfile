FROM python:3.12-slim
WORKDIR /app
COPY content/server.py /app/server.py
# Copy example content (you can mount a volume in compose to override)
COPY content /app/content
EXPOSE 8080
CMD ["python", "server.py", "/app/content", "0.0.0.0", "8080"]
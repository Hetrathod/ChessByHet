FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Keep exactly one worker: games live in this process's memory, so a second worker
# would split players into separate lobbies. gevent is needed for WebSockets.
CMD ["sh", "-c", "exec gunicorn -k gevent -w 1 -b 0.0.0.0:${PORT:-8000} app:app"]

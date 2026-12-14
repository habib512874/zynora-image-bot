FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY bot.py /app/bot.py
CMD ["python3", "bot.py"]

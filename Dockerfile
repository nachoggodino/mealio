FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MEALIO_DB=/data/mealio.sqlite3
WORKDIR /app
RUN groupadd --system --gid 10001 mealio && useradd --system --uid 10001 --gid 10001 mealio && mkdir /data && chown mealio:mealio /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY scripts/vendor_alpine.py scripts/vendor_alpine.py
RUN python scripts/vendor_alpine.py
USER mealio
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health',timeout=3).close()"
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--workers","1"]

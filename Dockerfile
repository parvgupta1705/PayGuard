FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ledgerguard ./ledgerguard
COPY static ./static
COPY data ./data
COPY models ./models
RUN mkdir -p /app/runtime && chown -R 10001:10001 /app/runtime
USER 10001
EXPOSE 8000
CMD ["python","-m","uvicorn","ledgerguard.main:app","--host","0.0.0.0","--port","8000"]

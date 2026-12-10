FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg PREFECT_SERVER_ANALYTICS_ENABLED=false
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY . .
RUN mkdir -p data/raw data/processed data/cache reports models
EXPOSE 8000 8501
CMD ["python","-m","uvicorn","api.main:app","--host","0.0.0.0","--port","8000"]

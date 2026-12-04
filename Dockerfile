# TextSense — Lightweight Cloud Production Dockerfile (Koyeb / Railway / Render, <200MB RAM)
# Includes Microsoft ODBC Driver 17 & 18 for SQL Server (pyodbc -> Azure SQL / SQL Server)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TEXTSENSE_HOST=0.0.0.0 \
    PORT=8502

# Install Microsoft ODBC Driver 17 & 18 for SQL Server
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gnupg2 unixodbc unixodbc-dev gcc g++ ca-certificates \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql17 msodbcsql18 \
    && apt-get purge -y --auto-remove gcc g++ curl gnupg2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install lightweight web/ML/SQL dependencies (fits 512MB free-tier cloud RAM)
RUN pip install --no-cache-dir \
    pandas==3.1.2 \
    numpy==2.5.5 \
    scikit-learn==1.9.1 \
    joblib==1.6.0 \
    pyodbc==5.5.0 \
    openpyxl==3.1.5

COPY 01_TRAIN_MODEL/model_card.json 01_TRAIN_MODEL/model_card.json
COPY 01_TRAIN_MODEL/outputs/best_model.joblib 01_TRAIN_MODEL/outputs/best_model.joblib
COPY 01_TRAIN_MODEL/outputs/type_model.joblib 01_TRAIN_MODEL/outputs/type_model.joblib
COPY 03_GIAO_DIEN 03_GIAO_DIEN
COPY 04_SQL_SERVER 04_SQL_SERVER

EXPOSE 8502

CMD ["sh", "-c", "if [ \"$TEXTSENSE_AUTO_INIT_DB\" = \"1\" ]; then python 04_SQL_SERVER/init_cloud_db.py || true; fi && exec python 03_GIAO_DIEN/serve_textsense.py"]

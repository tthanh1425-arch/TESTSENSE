# TextSense — Hugging Face Spaces Docker (16 GB RAM Free Tier: RoBERTa + ODBC 18 SQL Server)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TEXTSENSE_HOST=0.0.0.0 \
    PORT=7860 \
    HF_HOME=/tmp/hf_cache

# 1. Install Microsoft ODBC Driver 18 for SQL Server (pyodbc -> Azure SQL / SQL Server)
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl gnupg2 unixodbc unixodbc-dev gcc g++ ca-certificates \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && apt-get purge -y --auto-remove gcc g++ curl gnupg2 \
    && rm -rf /var/lib/apt/lists/*

# 2. Non-root user required by Hugging Face Spaces
RUN useradd -m -u 1000 user
WORKDIR /app

# 3. Install Python dependencies (PyTorch CPU + Transformers + sklearn + pyodbc)
RUN pip install --no-cache-dir \
        --extra-index-url https://download.pytorch.org/whl/cpu \
        torch \
    && pip install --no-cache-dir \
        transformers safetensors \
        pandas==3.1.2 numpy==2.5.5 scikit-learn==1.9.1 \
        joblib==1.6.0 pyodbc==5.5.0 openpyxl==3.1.5

# 4. Copy app, SQL scripts, and locked lightweight artifacts
COPY --chown=user:user 01_TRAIN_MODEL/model_card.json 01_TRAIN_MODEL/model_card.json
COPY --chown=user:user 01_TRAIN_MODEL/outputs/best_model.joblib 01_TRAIN_MODEL/outputs/best_model.joblib
COPY --chown=user:user 01_TRAIN_MODEL/outputs/type_model.joblib 01_TRAIN_MODEL/outputs/type_model.joblib
COPY --chown=user:user 03_GIAO_DIEN 03_GIAO_DIEN
COPY --chown=user:user 04_SQL_SERVER 04_SQL_SERVER

# 5. Pre-download RoBERTa hate-speech model into local offline folder during build
RUN python -c "from transformers import AutoTokenizer, AutoModelForSequenceClassification; m='facebook/roberta-hate-speech-dynabench-r4-target'; d='01_TRAIN_MODEL/outputs/roberta_hate_speech'; AutoTokenizer.from_pretrained(m).save_pretrained(d); AutoModelForSequenceClassification.from_pretrained(m).save_pretrained(d)" \
    && chown -R user:user /app

USER user
EXPOSE 7860

CMD ["python", "03_GIAO_DIEN/serve_textsense.py"]

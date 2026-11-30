# Empacotamento para deploy em container (Azure Container Apps, Render, etc.).
# ATENCAO: ainda nao foi construido/testado (o Docker Desktop estava desligado na Etapa 10).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# .streamlit/config.toml entra junto (desliga o vigia de arquivos e o GC forcado)
COPY . .

# As chaves NAO vao na imagem: passe HOST_PIN, GROQ_API_KEY_1..5, GEMINI_API_KEY_1..3 como variaveis de ambiente.
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"

CMD ["sh", "-c", "streamlit run app.py --server.port=${PORT:-8501} --server.address=0.0.0.0"]

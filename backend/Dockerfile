# API do JogoTeca (FastAPI). Construir:  docker build -t jogoteca-api backend
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Roda sem privilégios de administrador (boa prática de segurança)
RUN useradd --create-home --uid 10001 jogoteca && mkdir -p /srv/armazenamento/capas /srv/armazenamento/fotos && chown -R jogoteca /srv
USER jogoteca

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/saude').status==200 else 1)"

# --no-access-log: o próprio sistema registra cada requisição em JSON (app/logs.py)
# Contra DoS de conexões: --limit-concurrency responde 503 acima de 200 pedidos simultâneos (em vez de
# travar), e --timeout-keep-alive 5 fecha logo conexões ociosas (ataque "slowloris").
# Atrás de um proxy reverso, acrescente --forwarded-allow-ips <IP do proxy> para o limite por IP ver o IP real.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log",      "--limit-concurrency", "200", "--timeout-keep-alive", "5"]

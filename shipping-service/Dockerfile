# Q4.b & c : Image officielle Python 3.11 légère (Debian Slim)
FROM python:3.11-slim

# Évite la génération de fichiers .pyc et affiche les logs Python en temps réel
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Q5.c : Répertoire de travail dans le conteneur
WORKDIR /app

# Q6 : Copie et installation des dépendances avant le code source (cache de couches)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copie du dossier app/, des certificats mTLS et du script de démarrage
COPY app/ ./app/
COPY certs/ ./certs/
COPY start.sh .
RUN chmod +x start.sh

# Q7.a : Déclaration du port d'écoute
EXPOSE 8086

# Q7.b : Lancement du consumer RabbitMQ + API FastAPI (avec mTLS)
CMD ["./start.sh"]
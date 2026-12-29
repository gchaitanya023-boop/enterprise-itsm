# Planted on purpose, to show the security agents. Never merge this.
FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt cleanup.py ./
RUN pip install --no-cache-dir -r requirements.txt
HEALTHCHECK NONE
CMD ["python", "cleanup.py"]

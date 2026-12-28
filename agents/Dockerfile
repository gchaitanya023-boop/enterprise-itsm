FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

# Copied first, so that Docker reuses this slow step until the list changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY approved_images.json .
COPY app app
RUN useradd --create-home --uid 10001 agents


# Only Jenkins builds this stage.
FROM base AS test
# The tests make small Git projects, to try real changes on them.
RUN apt-get update \
  && apt-get install --yes --no-install-recommends git \
  && rm -rf /var/lib/apt/lists/*
COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY deploy deploy
COPY policy policy
COPY tests tests
USER 10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=/tmp/reports/agents.xml"]


# For the presentation server: shows saved runs, and cannot start or change anything.
# So it needs no AI model, no Docker, no Git and no password.
FROM base AS final
RUN python -m pip uninstall --yes pip
COPY deploy deploy
COPY saved saved
USER 10001

EXPOSE 8100
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
  CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8100/api/runs', timeout=4)"]
CMD ["python", "-m", "app", "web", "--saved", "--host", "0.0.0.0"]

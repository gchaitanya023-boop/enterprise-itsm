# Only Jenkins uses this image, to run the tests of the agents.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

# The tests make small Git projects, to try real changes on them.
RUN apt-get update \
  && apt-get install --yes --no-install-recommends git \
  && rm -rf /var/lib/apt/lists/*

# Copied first, so that Docker reuses this slow step until the list changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml approved_images.json ./
COPY app app
COPY tests tests

RUN useradd --create-home --uid 10001 agents
USER 10001

# It runs once and stops, so there is no health to watch.
HEALTHCHECK NONE
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=/tmp/reports/agents.xml"]

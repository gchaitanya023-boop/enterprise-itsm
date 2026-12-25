# The source code and its libraries. Node is needed only for building and testing.
FROM node:24-slim AS source
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .


# Only Jenkins builds this stage.
FROM source AS test
CMD ["npx", "vitest", "run", "--reporter=default", "--reporter=junit", "--outputFile.junit=/tmp/reports/frontend.xml"]


# Turn the React code into plain files.
FROM source AS build
RUN npm run build


# A small web server that holds only those files. It does not run as root.
# "slim" leaves out extra packages that we do not use, and their security holes.
FROM nginx/nginx-unprivileged:stable-alpine-slim AS final
USER root
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
USER 101

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]

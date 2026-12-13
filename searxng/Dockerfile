FROM searxng/searxng:latest

# Install this repository's SearXNG configuration.
COPY settings.yml /etc/searxng/settings.yml
COPY limiter.toml /etc/searxng/limiter.toml

# Hostless should expose container port 8080.
ENV SEARXNG_PORT=8080
ENV SEARXNG_BIND_ADDRESS=0.0.0.0
ENV SEARXNG_LIMITER=false

EXPOSE 8080

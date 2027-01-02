# drs-downloader — Ö1 show downloader, a small Python web app.
# The program is fetched from GitHub at build time, from the branch "downloader"
# of https://github.com/refap3/drsrepo, so nothing is vendored into this folder.
FROM alpine/git:latest AS fetch
# DRS_SHA is passed by install.sh/update.sh (newest commit of the branch) purely
# to bust the Docker build cache when the program changes.
ARG DRS_SHA=unknown
RUN echo "wanted: ${DRS_SHA}" \
    && git clone --depth 1 --single-branch -b downloader https://github.com/refap3/drsrepo.git /src \
    && git -C /src rev-parse HEAD > /src/commit

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Copies finished files to a Windows share (optional, see README)
RUN apt-get update && apt-get install -y --no-install-recommends smbclient && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# No .git folder here: the program updates itself only in a clone. In the
# container, update.sh does that.
COPY --from=fetch /src/drs_downloader.py /src/page.html /src/exclude.txt /src/commit ./
COPY entrypoint.py busy.py ./
CMD ["python", "/app/entrypoint.py"]

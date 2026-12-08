FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir '.[tuya]' \
    && python -m pip check \
    && groupadd -g 10001 probe \
    && useradd -u 10001 -g 10001 -M probe \
    && install -d -m 0700 -o 10001 -g 10001 /data
USER 10001:10001
RUN python -c "import tuya_sharing, qrcode; from cryptography.hazmat.primitives.ciphers.aead import AESGCM; print('Tuya SDK:', tuya_sharing.__version__)" \
    && alexa-tuya --help
ENV TUYA_SESSION_PATH=/data/session.json
ENTRYPOINT ["alexa-tuya"]
CMD ["--help"]

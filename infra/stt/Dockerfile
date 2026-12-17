# Review and test tag updates explicitly; see docs/03-operations-and-testing.md.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Pin the verified POCO F1 runtime for reproducible aarch64 rebuilds.
# The Korean spacing fix in k2-fsa/sherpa-onnx#4132 applies to Transducer models,
# not SenseVoice's separate result conversion.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir "sherpa-onnx==2.0.4" \
    && pip install --no-cache-dir --no-deps --require-hashes -r /tmp/requirements.txt

WORKDIR /app
COPY stt_server.py /app/stt_server.py

CMD ["python3", "/app/stt_server.py"]

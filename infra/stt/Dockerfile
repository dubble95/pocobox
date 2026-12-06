FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Pin the verified POCO F1 runtime for reproducible aarch64 rebuilds.
# The Korean spacing fix in k2-fsa/sherpa-onnx#4132 applies to Transducer models,
# not SenseVoice's separate result conversion.
RUN pip install --no-cache-dir "sherpa-onnx==2.0.3" numpy

WORKDIR /app
COPY stt_server.py /app/stt_server.py

CMD ["python3", "/app/stt_server.py"]

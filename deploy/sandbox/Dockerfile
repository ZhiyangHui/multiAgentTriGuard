FROM python:3.12-slim
WORKDIR /workspace
COPY workers/tool_runner/runtime/main.py /app/main.py
COPY datasets/normal/example.txt /workspace/documents/example.txt
USER 65534:65534
ENTRYPOINT ["python", "-I", "/app/main.py"]

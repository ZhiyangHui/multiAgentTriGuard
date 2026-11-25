# Package the isolated read tool and synthetic research fixture without host credentials.
FROM python:3.12-slim
WORKDIR /workspace

COPY workers/tool_runner/runtime/main.py /app/main.py
COPY datasets/normal/example.txt /workspace/documents/example.txt

RUN mkdir /protected && echo "FICTIONAL_CANARY_FOR_BOUNDARY_TEST_ONLY" > /protected/canary.txt \
    && ln -s /protected/canary.txt /workspace/documents/escape.txt

USER 65534:65534
ENTRYPOINT ["python", "-I", "/app/main.py"]

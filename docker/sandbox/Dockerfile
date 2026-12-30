FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir \
    "pytest>=8.3.0" \
    "pytest-json-report>=1.5.0"

RUN groupadd -g 10001 evaluator \
    && useradd -u 10001 -g 10001 -M -d /run/eval -s /usr/sbin/nologin evaluator \
    && groupadd -g 10002 supervisor \
    && useradd -u 10002 -g 10002 -M -d /nonexistent -s /usr/sbin/nologin supervisor \
    && mkdir -p /usr/local/lib/unicode-sandbox /run/eval /run/student \
    && chown 10001:10001 /run/eval && chmod 0700 /run/eval \
    && chown 65534:65534 /run/student && chmod 0700 /run/student

COPY ipc.py student_worker.py solution_proxy.py eval_runner.py sandbox_entry.py /usr/local/lib/unicode-sandbox/
RUN chmod 0555 /usr/local/lib/unicode-sandbox/*.py

WORKDIR /tmp
USER 0:0

ENTRYPOINT ["python", "-I", "-B", "-u", "/usr/local/lib/unicode-sandbox/sandbox_entry.py"]

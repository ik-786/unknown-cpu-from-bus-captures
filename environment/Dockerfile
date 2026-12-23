# The first stage runs the processor; only the memory images and the traces go into the final image.
FROM python:3.11-slim AS captures
COPY build /build
RUN python /build/make_captures.py /captures

FROM python:3.11-slim
RUN pip install --no-cache-dir pytest==8.3.4
WORKDIR /app
COPY app /app
COPY --from=captures /captures /app/captures

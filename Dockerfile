FROM python:3.11-slim

LABEL org.opencontainers.image.source="https://github.com/Krishna02213/ask-your-db"

# Apply Debian fixes and remove unused system Python build tooling.
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall --yes setuptools wheel

# Create non-root user with UID 1000 (standard for Hugging Face Spaces)
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1

WORKDIR $HOME/app

# Copy requirements and install dependencies
COPY --chown=user:user backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir --user -r backend/requirements.txt

# Copy backend and frontend source files
COPY --chown=user:user backend/ ./backend/
COPY --chown=user:user frontend/ ./frontend/

# Expose Hugging Face Space port
EXPOSE 7860

# Run FastAPI with uvicorn on port 7860
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860"]

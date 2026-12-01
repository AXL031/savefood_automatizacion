FROM python:3.12-slim

WORKDIR /code
COPY backend/ .
COPY foodsave-ml/ /code/foodsave-ml/
# requirements.lock fija las versiones verificadas (ARQ-009); pyproject.toml conserva los rangos admitidos.
RUN pip install --no-cache-dir -c requirements.lock '.[ml]'
RUN groupadd --system foodsave && useradd --system --gid foodsave --home-dir /code foodsave \
    && mkdir -p /code/model_artifacts /code/telegram_secrets /code/beat \
    && chown -R foodsave:foodsave /code
USER foodsave
CMD ["uvicorn", "app.principal:app", "--host", "0.0.0.0", "--port", "8000"]

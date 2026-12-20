FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=foodonline_main.settings_render

# System libraries GeoDjango loads at runtime (GDAL, GEOS, PROJ).
# Python bindings for GDAL are not needed: Django talks to libgdal directly.
RUN apt-get update && apt-get install -y --no-install-recommends \
        gdal-bin \
        libgdal-dev \
        libgeos-dev \
        libproj-dev \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf "$(ldconfig -p | awk '/^[[:space:]]*libgdal\.so\.[0-9]+[[:space:]]/{print $NF; exit}')" /usr/lib/libgdal.so \
    && ln -sf "$(ldconfig -p | awk '/^[[:space:]]*libgeos_c\.so\.[0-9]+[[:space:]]/{print $NF; exit}')" /usr/lib/libgeos_c.so \
    && test -e /usr/lib/libgdal.so && test -e /usr/lib/libgeos_c.so

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

# Collect static files at build time. settings_build supplies placeholder
# values only for this step; no real secrets exist in the image.
RUN python manage.py collectstatic --noinput --settings=foodonline_main.settings_build \
    && chmod +x start.sh \
    && useradd --create-home --uid 10001 app \
    && chown -R app:app /app

USER app

EXPOSE 8000
CMD ["./start.sh"]

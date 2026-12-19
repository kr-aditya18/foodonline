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
    && ln -sf "$(find /usr/lib -name 'libgdal.so*' | grep -v python | head -1)" /usr/lib/libgdal.so \
    && ln -sf "$(find /usr/lib -name 'libgeos_c.so*' | head -1)" /usr/lib/libgeos_c.so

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

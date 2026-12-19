FROM php:8.3-fpm-bookworm

ENV COMPOSER_ALLOW_SUPERUSER=0

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    libicu-dev \
    libzip-dev \
    unzip \
    && docker-php-ext-install -j"$(nproc)" \
        intl \
        opcache \
        pcntl \
        pdo_pgsql \
        zip \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Tune PHP runtime for safe uploads and CPU-friendly OPcache
RUN printf '%s\n' \
    'upload_max_filesize=50M' \
    'post_max_size=52M' \
    'memory_limit=512M' \
    'expose_php=Off' \
    'opcache.enable=1' \
    'opcache.validate_timestamps=0' \
    'opcache.max_accelerated_files=16000' \
    > /usr/local/etc/php/conf.d/99-sovereign.ini

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser \
    && mkdir -p /var/www/html \
    && chown -R appuser:appgroup /var/www/html

WORKDIR /var/www/html
USER appuser

EXPOSE 9000
CMD ["php-fpm"]

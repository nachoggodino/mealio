# Mealio

Planificador doméstico de comidas y cenas, diseñado para una Raspberry Pi. FastAPI + SQLite + HTML/CSS/Alpine.js, sin Node ni compilación del frontend en producción.

## Arranque rápido

```bash
git clone https://github.com/nachoggodino/mealio.git
cd mealio
cp .env.example .env
docker compose up -d --build --wait
```

Abre http://localhost:8000. El contenedor funciona como usuario no root, almacena la base de datos en el volumen mealio-data y tiene un healthcheck. No uses docker compose down -v salvo que quieras eliminar los datos.

Para usarlo desde una tablet o móvil de tu red doméstica, modifica MEALIO_BIND=0.0.0.0 en .env, ejecuta docker compose up -d y abre http://IP_DE_LA_RASPBERRY:8000. La app no tiene autenticación: no publiques el puerto en Internet; utiliza una red de confianza, VPN o un proxy con autenticación. No subas .env a GitHub.

La imagen base es multi-arquitectura. CI comprueba linux/arm64 por emulación; una Raspberry con sistema de 64 bits es la opción recomendada. Falta validar en hardware real.

## Funcionalidad

- Menú diario, semanal y tres semanas. La vista inicial depende de tamaño y orientación. Las semanas comienzan el lunes; los bloques son intervalos móviles de 21 días, no ciclos fijos anuales.
- Catálogo de platos/eventos con etiquetas, turno preferido e ingredientes y horas de descongelación.
- Planes reutilizables de 14 o 42 asignaciones. Los platos pueden repetirse, el algoritmo respeta los turnos y los comodines, y minimiza repeticiones en días consecutivos mediante intentos aleatorios. Si no encuentra una solución sin repeticiones, avisa; no garantiza encontrar el óptimo global.
- Las selecciones incompatibles se rechazan con un error. Se previsualiza antes de aplicar y se puede regenerar. El modo rellenar conserva exactamente los huecos ocupados, no redistribuye los platos descartados.
- El modo mover permite arrastrar (Pointer Events) o tocar origen/destino. Los cambios manuales no están limitados por el turno preferido.
- No se permite eliminar platos referenciados por menús o planes. Primero hay que quitar esas referencias. Editar un plato cambia su presentación también en el histórico.
- Tema según preferencias del sistema. View Transitions cuando el navegador las soporta; fallback a diálogo nativo.
- Sin datos de ejemplo en producción.

## Telegram

Crea un bot con BotFather, inicia una conversación con él y obtiene el identificador de tu chat. Configura TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID y opcionalmente TELEGRAM_TIME (HH:MM) en .env. Reinicia con docker compose up -d.

El scheduler interno usa Europe/Madrid y envía el menú de mañana y los ingredientes marcados para descongelar a las 21:00 por defecto. Si falla, reintenta cada minuto hasta medianoche. Guarda el día notificado en SQLite; después de reiniciar no debería repetir un envío registrado. Un fallo entre el envío a Telegram y el commit puede causar duplicación: no hay exactamente-una-vez entre sistemas externos. No hay recordatorio matutino ni cálculo de alertas anticipadas para descongelaciones de más de una noche. El envío se desactiva sin credenciales. Mantén un solo proceso de servidor.

## Desarrollo y pruebas

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/vendor_alpine.py
python -m pytest -q
uvicorn app.main:app --reload
```

Alpine 3.14.9 se descarga al preparar la imagen o el entorno local y se sirve desde /static/alpine.min.js. No se usa un CDN en tiempo de ejecución. La compilación inicial necesita Internet.

API documentada en /docs. GET /api/menu?from=2026-12-07&to=2026-12-27, PUT /api/menu/{date}/{slot} (dish_id o null), POST /api/menu/swap, CRUD /api/dishes y /api/plans, POST /api/plans/generate, POST /api/plans/{id}/apply, GET /api/today y GET /health.

CI: pruebas unitarias del reparto y notificaciones, integración API/SQLite, sintaxis JS, Docker Compose con persistencia, smoke test de navegador en cuatro tamaños y build ARM64. Los tests del navegador usan Playwright Python exclusivamente en CI, no en la aplicación.

## Backups

Para una copia consistente en frío, para el contenedor (docker compose stop), realiza una copia del volumen mealio-data y vuelve a arrancar (docker compose start). No copies solo el fichero SQLite mientras hay escrituras activas; utiliza la API de backup de SQLite si necesitas una copia online.

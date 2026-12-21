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
- Catálogo de platos/eventos con una categoría opcional (carne, pescado, pollo, pasta o vegetariano), turno preferido e ingredientes marcados para descongelar.
- Planes reutilizables de 14 o 42 asignaciones. Los platos pueden repetirse, el algoritmo respeta los turnos y los comodines, y optimiza las preferencias de día de la semana, fin de semana y primeros días del plan mediante asignación de coste mínimo; después prioriza las fechas más tempranas y reduce las repeticiones de forma heurística. Los planes pueden ser parciales e iniciar cualquier día. En modo sobrescribir se limpia todo el intervalo, incluidos huecos sin asignación.
- Las selecciones incompatibles se rechazan con un error. Se previsualiza antes de aplicar y se puede regenerar. El modo rellenar conserva exactamente los huecos ocupados, no redistribuye los platos descartados.
- El modo mover permite tocar origen y destino, incluso huecos vacíos. Los cambios manuales no están limitados por el turno preferido.
- No se permite eliminar platos referenciados por menús o planes. Primero hay que quitar esas referencias. Editar un plato cambia su presentación también en el histórico.
- Tema claro u oscuro mediante selector en cabecera, con preferencia local por navegador. El tema inicial sigue al sistema solo hasta la primera elección. View Transitions cuando el navegador las soporta; fallback a diálogo nativo.
- Sin datos de ejemplo en producción.

## Telegram

Configura TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID en .env; las horas locales TELEGRAM_DINNER_TIME y TELEGRAM_LUNCH_TIME (por defecto ambas 17:00) controlan respectivamente la cena de hoy y la comida de mañana. El bot se ejecuta en un contenedor separado: docker compose --profile telegram up -d --build. Sin ese perfil no se arranca el bot.

El bot avisa si hay ingredientes marcados para descongelar, permite confirmar cada aviso mediante el botón Confirm o respondiendo al mensaje con hecho, listo o confirmar. Reenvía cada hora hasta la confirmación. Los botones +3 horas y +6 horas aplazan el siguiente aviso, incluso después de medianoche o de reiniciar el bot. Si cambia o desaparece el plato/ingrediente, el aviso previo se invalida. SQLite conserva las confirmaciones, la última hora de envío y el offset de Telegram. Utiliza un único bot por base de datos. No hay garantía exactamente-una-vez si falla el proceso entre el envío y su registro. No se envían notificaciones reales desde la demo.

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

API documentada en /docs. GET /api/menu?from=2026-12-07&to=2026-12-27, PUT /api/menu/{date}/{slot} (dish_ids con hasta dos IDs, o el antiguo dish_id o null), POST /api/menu/{date}/{slot}/dish (creación y asignación simultáneas), POST /api/menu/swap, CRUD /api/dishes y /api/plans, POST /api/plans/generate, POST /api/plans/{id}/apply, GET /api/today y GET /health.

CI: pruebas unitarias del reparto y notificaciones, integración API/SQLite, sintaxis JS, Docker Compose con persistencia, smoke test de navegador en cuatro tamaños y build ARM64. Los tests del navegador usan Playwright Python exclusivamente en CI, no en la aplicación.

## Backups

Para una copia consistente en frío, para el contenedor (docker compose stop), realiza una copia del volumen mealio-data y vuelve a arrancar (docker compose start). No copies solo el fichero SQLite mientras hay escrituras activas; utiliza la API de backup de SQLite si necesitas una copia online.

## Retención y demo

El calendario conserva como máximo seis meses naturales anteriores y posteriores a hoy (Europe/Madrid). Se limpia al iniciar, cada hora y al consultar el menú; no admite nuevas asignaciones fuera de ese intervalo. La migración elimina la columna antigua de horas de descongelación; realiza un backup antes de actualizar una instalación existente. La demo conserva los datos en localStorage y no utiliza Telegram.

Los platos archivados permanecen en el catálogo, calendario y plantillas existentes, pero no se ofrecen en los selectores y se omiten al generar un plan. Desarchivar recupera su disponibilidad. Editar y guardar un plan retira explícitamente sus referencias archivadas. Desliza horizontalmente para cambiar de periodo; el scroll vertical sigue disponible.

Cada turno admite hasta dos platos o eventos distintos. Activa x2 en el selector; Crear nuevo permite crear y asignar un elemento directamente. Los planes conservan una asignación por turno. El bot agrupa los ingredientes que necesitan descongelación de ambos platos en un único aviso por turno.

Los colores se derivan de la categoría seleccionada, no del nombre. Los eventos conservan su propio color y los platos sin categoría son neutros. La migración de las antiguas etiquetas intenta inferir una categoría una sola vez; revisa los platos migrados. Las etiquetas se eliminan del esquema.

## Aplicación instalable (PWA)

Mealio incorpora un manifest, iconos PNG de 192/512 px (incluido maskable), favicon SVG/PNG y Apple Touch Icon. En Android/Chrome o Brave usa el menú del navegador y «Instalar aplicación» o «Añadir a pantalla de inicio»; en iOS/Safari usa Compartir > Añadir a pantalla de inicio. El service worker requiere HTTPS o localhost; para instalar desde la Raspberry por su IP de red local, configura HTTPS con un proxy inverso y un certificado de confianza. La demo conserva los datos locales y puede funcionar offline después de una primera carga completa. En la instalación real solo se cachea la interfaz: la API necesita conexión y nunca se cachean datos del menú ni peticiones de escritura.

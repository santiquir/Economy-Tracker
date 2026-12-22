# Configuración, Inteligencia Artificial y Respaldos

[← Volver al README](../README.md) · [Índice de documentación](README.md) · [Arquitectura y diagramas →](arquitectura.md)

Todas las variables de entorno y servicios externos de EconomyTracker son **opcionales**: la aplicación contable funciona al 100% sin conexión a Internet ni claves de API.

---

## Tabla de contenidos

- [Variables de entorno (`.env`)](#variables-de-entorno-env)
- [Configuración del Asistente IA (Zero-Breakage)](#configuración-del-asistente-ia-zero-breakage)
  - [Proveedores compatibles](#proveedores-compatibles)
  - [Prompt maestro editable en caliente](#prompt-maestro-editable-en-caliente)
- [Respaldos verificados (SHA-256) y migraciones](#respaldos-verificados-sha-256-y-migraciones)

---

## Variables de entorno (`.env`)

Copiá [`.env.example`](../.env.example) como `.env` en la raíz del proyecto (o junto al ejecutable portable) y modificá únicamente lo que necesites:

| Variable | Por defecto | Descripción |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///<carpeta>/finanzas.db` | Cadena de conexión de SQLAlchemy. |
| `SQL_ECHO` | `false` en ejecutables/Docker (`true` en dev) | Muestra las consultas SQL por consola si vale `true`. |
| `UI_DATA_DIR` | `user_data` | Carpeta para preferencias visuales, imágenes subidas, caché de divisas y respaldos. |
| `ET_PORT` | `8000` | Puerto HTTP predeterminado para `launcher.py`. |
| `IA_HABILITADA` | `true` | Interruptor global de entorno para permitir o bloquear el módulo de IA. |
| `IA_PROVEEDOR` | `gemini` | Proveedor inicial: `gemini`, `openai_compatible` u `ollama`. |
| `IA_MODELO` | `gemini-3.5-flash-lite` | Modelo utilizado por defecto si no se cambia desde Ajustes. |
| `IA_API_KEY` | *(vacío)* | Clave de API para `gemini` u `openai_compatible` (nunca se guarda en la base de datos). |
| `IA_URL_BASE` | *(vacío)* | URL base personalizada del proveedor de IA. |
| `IA_TIMEOUT_SEGUNDOS` | `20` | Tiempo máximo de espera (1–120 s) por consulta al proveedor de IA. |
| `IA_PROMPT_PATH` | *(vacío)* | Ruta personalizada al archivo `.md` de instrucciones del asistente. |
| `GITHUB_TOKEN` | *(vacío)* | Token de solo lectura opcional para consultar actualizaciones en forks privados. |
| `ACTUALIZACIONES_PERMITIR_APLICAR` | `true` (`false` en Docker) | Habilita o bloquea la aplicación remota de actualizaciones por Git desde la UI. |
| `ET_DISABLE_SELF_RESTART` | `0` (`1` en escritorio/Docker) | Evita el auto-reinicio por `os.execv` cuando el proceso es administrado externamente. |
| `DOLARAPI_URL_BASE` | `https://dolarapi.com` | Endpoint base para cotizaciones de divisas. |
| `DOLARAPI_TIMEOUT_SEGUNDOS` | `4` | Timeout de red antes de recurrir automáticamente a la caché offline. |
| `DOLARAPI_CACHE_TTL_SEGUNDOS` | `300` | Tiempo de vigencia en segundos de la caché local de cotizaciones. |

---

## Configuración del Asistente IA (Zero-Breakage)

El módulo de IA está aislado bajo una arquitectura **Zero-Breakage**:
- Si la IA está desactivada en **Ajustes → Inteligencia Artificial**, la sección **Asistente IA** se oculta automáticamente de la barra lateral para mantener limpia la interfaz.
- Si falta la API Key, vence el tiempo de espera o se corta Internet, el resto del sistema sigue operando sin interrupciones.

### Proveedores compatibles

1. Definí `IA_API_KEY` en tu archivo `.env` (no hace falta para Ollama local) y reiniciá la app.
2. Entrá a **Ajustes → Inteligencia Artificial**, activá el asistente y elegí proveedor y modelo:

| Proveedor | Valor `proveedor` | Modelo recomendado | `url_base` por defecto | Requiere `IA_API_KEY` |
| :--- | :--- | :--- | :--- | :--- |
| **Google Gemini** | `gemini` | `gemini-3.5-flash-lite` | `https://generativelanguage.googleapis.com/v1beta` | Sí ([Google AI Studio](https://aistudio.google.com/api-keys)) |
| **OpenAI / Compatible** | `openai_compatible` | `gpt-4o-mini` *(o Groq / OpenRouter / LM Studio)* | `https://api.openai.com/v1` | Sí |
| **Ollama (100% local)** | `ollama` | `llama3.2` | `http://localhost:11434` | No |

En la misma pestaña podés definir tu **contexto financiero personal** (por ejemplo: *"Cobro a principio de mes y busco ahorrar un 20%"*), que se adjunta junto al snapshot numérico verificado del período (patrimonio, flujo sin transferencias internas, categorías, presupuestos y estado de ahorros).

### Prompt maestro editable en caliente

Las reglas de análisis, formato y tono del asistente viven en [`prompts/sistema_financiero.md`](../prompts/sistema_financiero.md).

- Podés editar ese archivo con cualquier editor de texto: **se recarga en caliente** en la siguiente consulta sin reiniciar el servidor.
- En la edición ejecutable portable, si creás `prompts/sistema_financiero.md` al lado del ejecutable, tiene prioridad automática sobre el prompt base integrado.
- Si el archivo faltara o quedara vacío, el backend aplica automáticamente un prompt interno de respaldo seguro.

---

## Respaldos verificados (SHA-256) y migraciones

Desde **Ajustes → Utilidades y Respaldo** podés exportar y restaurar toda tu información en formato JSON:

- **Exportación a medida:** incluye casillas independientes para decidir si querés incorporar tus **preferencias visuales/pizarra** y la **configuración no sensible de IA** (las claves de `.env` jamás se exportan).
- **Integridad y seguridad:** cada archivo lleva un hash canónico **SHA-256** que se valida antes de importar. Antes de sobrescribir datos durante una restauración, EconomyTracker guarda automáticamente una copia de resguardo previa en `user_data/backups/pre_import_*.json` dentro de una transacción atómica SQLite (`BEGIN IMMEDIATE`).
- **Migraciones automáticas:** al iniciar la aplicación, **Alembic** verifica y actualiza el esquema de `finanzas.db` automáticamente (adoptando de forma transparente bases creadas en versiones anteriores sin perder registros).

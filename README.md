# EconomyTracker

![Versión](https://img.shields.io/badge/versión-1.7.0-22a06b)
![Python](https://img.shields.io/badge/Python-3.13-3b82f6)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![SQLite](https://img.shields.io/badge/SQLite-SQLAlchemy_2.0-003b57)
![Licencia](https://img.shields.io/badge/Licencia-MIT-f59e0b)

Aplicación *local-first* para el control de finanzas personales, pensada para ejecutarse en tu PC, servidor doméstico o Android. Incluye contabilidad atómica en SQLite, pizarra 2D de widgets, metas de ahorro con alertas preventivas, cotizaciones en vivo con respaldo offline y análisis financiero opcional con IA.

> Frontend en **HTML5, CSS3 y JavaScript ES6 Vanilla** (sin frameworks ni CDNs externos), servido por **FastAPI**.

[Inicio rápido](#inicio-rápido) · [Vista previa](#vista-previa) · [Documentación](docs/README.md) · [Releases](https://github.com/santiquir/Economy-Tracker/releases)

---

## Vista previa

![Dashboard — Pizarra de widgets y cotizaciones](preview/Dashboard.png)

| Movimientos | Cuentas y Categorías |
| :---: | :---: |
| ![Movimientos](preview/Movimientos.png) | ![Cuentas y Categorías](preview/Cuentas%20y%20categorias.png) |
| **Presupuestos** | **Ahorros y Metas** |
| ![Presupuestos](preview/Presupuesto.png) | ![Ahorros y Metas](preview/Ahorro.png) |
| **Asistente IA** | **Personalización y Ajustes** |
| ![Asistente IA](preview/Ia.png) | ![Personalización](preview/Personalizacion.png) |

---

## Características principales

- **Contabilidad atómica:** cuentas, categorías, ingresos, egresos, transferencias y presupuestos mensuales con saldos consistentes en SQLite.
- **Tablero 2D personalizable:** 26 widgets libres y redimensionables (gráficos, cotizaciones, resumen de ahorros, vencimientos, anotador, calculadora, calendario y más).
- **Ahorros y metas:** objetivos opcionales, hitos alcanzables, historial propio y alerta preventiva (`HTTP 409`) si un gasto toca tus ahorros.
- **Cotizaciones offline-first:** integración con [DolarApi](https://dolarapi.com/) que conserva el último valor guardado si no hay conexión.
- **Asistente IA opcional (Zero-Breakage):** compatible con Google Gemini (`gemini-3.5-flash-lite`), APIs OpenAI-compatible y Ollama local, con prompt editable en caliente.
- **Personalización minimalista:** tema claro/oscuro, paleta, tipografía, marca, fondo y modo privacidad guardados en el servidor.
- **Respaldos y migraciones:** exportación/importación JSON con verificación SHA-256 y migraciones automáticas con Alembic.
- **Actualizaciones opcionales:** aviso discreto desde GitHub cuando hay versiones nuevas, sin obligar a actualizar.

---

## Inicio rápido

- **Windows:** descargá `EconomyTracker-Windows-x64.zip` desde [Releases](https://github.com/santiquir/Economy-Tracker/releases), descomprimilo y hacé doble clic en **`EconomyTracker.exe`** *(o usá `Iniciar_EconomyTracker.vbs` desde el código fuente)*.
- **Linux:** descargá `EconomyTracker-Linux-x64.tar.gz` desde [Releases](https://github.com/santiquir/Economy-Tracker/releases), descomprimilo y ejecutá **`./EconomyTracker`** *(o `./Iniciar_EconomyTracker.sh` desde el código fuente)*.
- **Android:** instalala en 2 toques desde Chrome como **PWA** conectada a tu PC/servidor, o auto-hospedala en el celular con Termux:
  ```bash
  curl -fsSL https://raw.githubusercontent.com/santiquir/Economy-Tracker/main/scripts/instalar_android.sh | bash
  ```
- **Servidor / Docker:**
  ```bash
  docker compose up -d --build
  ```
  Disponible en `http://localhost:8000`.

> Para pasos detallados, instalación manual por consola, compilación de ejecutables o acceso remoto seguro, consultá la **[Guía de instalación](docs/instalacion.md)** y la **[Guía de servidor](docs/servidor.md)**.

---

## Documentación

| Guía | Qué vas a encontrar |
| :--- | :--- |
| **[Índice general](docs/README.md)** | Punto de entrada a toda la documentación del proyecto. |
| **[Instalación y uso diario](docs/instalacion.md)** | Windows, Linux, Android (PWA y Termux de 1 toque), instalación manual y compilación. |
| **[Montar un servidor](docs/servidor.md)** | Docker Compose, red local LAN, `systemd`, inicio automático Windows, Tailscale, Caddy HTTPS y actualizaciones. |
| **[Configuración, IA y respaldos](docs/configuracion-y-ia.md)** | Variables `.env`, Gemini / OpenAI / Ollama, prompt maestro `.md`, backups SHA-256 y Alembic. |
| **[Arquitectura y diagramas](docs/arquitectura.md)** | Diagramas Mermaid (arquitectura, ER de 9 tablas, flujos clave) y diagrama UML 2. |

---

## Licencia

Distribuido bajo la licencia **MIT**. Consultá [LICENSE](LICENSE) para más detalles.

# EconomyTracker

![Versión](https://img.shields.io/badge/versión-1.7.0-22a06b)
![Python](https://img.shields.io/badge/Python-3.13-3b82f6)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![SQLite](https://img.shields.io/badge/SQLite-SQLAlchemy_2.0-003b57)
![Licencia](https://img.shields.io/badge/Licencia-MIT-f59e0b)

**EconomyTracker** es una aplicación web *local-first* para el seguimiento de finanzas personales, diseñada para ejecutarse en tu propia PC, en un servidor doméstico o incluso en Android. Combina contabilidad atómica con SQLite, un tablero 2D de widgets redimensionables, módulo de ahorros con hitos y alertas preventivas, cotizaciones en vivo con respaldo offline, y análisis financiero opcional mediante IA.

> Sin frameworks pesados en el navegador ni dependencias de CDN externos: el frontend está construido en **HTML5, CSS3 y JavaScript ES6 puro**, servido directamente por **FastAPI**.

---

## Tabla de contenidos

- [Características principales](#características-principales)
- [Arquitectura y diagramas](#arquitectura-y-diagramas)
- [Instalación y uso diario (1 clic)](#instalación-y-uso-diario-1-clic)
  - [Windows](#windows)
  - [Linux](#linux)
  - [Android](#android)
  - [Compilar tu propio ejecutable](#compilar-tu-propio-ejecutable)
- [Montar un servidor](#montar-un-servidor)
  - [Opción 1: Docker Compose](#opción-1-docker-compose)
  - [Opción 2: Servidor nativo en red local (LAN)](#opción-2-servidor-nativo-en-red-local-lan)
  - [Acceso remoto seguro (Tailscale y Caddy HTTPS)](#acceso-remoto-seguro-tailscale-y-caddy-https)
  - [Actualizaciones opcionales desde GitHub](#actualizaciones-opcionales-desde-github)
- [Configuración y variables de entorno](#configuración-y-variables-de-entorno)
  - [Configuración rápida de IA](#configuración-rápida-de-ia)
- [Licencia](#licencia)

---

## Características principales

| Módulo | Qué incluye |
| :--- | :--- |
| **Contabilidad central** | CRUD completo de cuentas, categorías, ingresos, egresos, transferencias entre cuentas y presupuestos mensuales por categoría. Saldos actualizados de forma atómica en SQL (`BEGIN IMMEDIATE` y `CHECK >= 0`). |
| **Tablero 2D personalizable** | Pizarra libre de **26 widgets** redimensionables desde el borde, posicionables en cualquier lugar, con título e ícono personalizables (o sin ícono). Incluye gráficos, resumen de ahorros, anotador, reloj, lista de tareas, vencimientos, ritmo de gasto, top gastos, calculadora y calendario de actividad. |
| **Ahorros y metas** | Sección dedicada con metas opcionales, hitos alcanzables, historial de movimientos (`DEPOSITO`, `RETIRO`, `USO_GASTO`), widget de resumen y protección activa: si un gasto o transferencia invade tus ahorros, el backend devuelve `HTTP 409` y pide confirmación explícita. |
| **Cotizaciones en vivo (offline-first)** | Integración con [DolarApi](https://dolarapi.com/) para mostrar distintas cotizaciones del dólar en widgets. Si no hay conexión, nunca rompe el sistema y conserva la última información almacenada en caché. |
| **Análisis con IA (Zero-Breakage)** | Soporte intercambiable para **Google Gemini** (`gemini-3.5-flash-lite` por defecto), APIs **OpenAI-compatible** y **Ollama local**. Se activa/desactiva desde Ajustes, usa un prompt maestro editable en caliente (`prompts/sistema_financiero.md`) e incluye un snapshot con tus datos de cuentas, movimientos, presupuestos y ahorros. |
| **Estudio de Apariencia** | Personalización persistida en el servidor (`user_data/`): tema claro/oscuro, colores, bordes, sombras, tipografía, marca, logo, imagen de fondo, barra lateral contraíble y diseño responsive. |
| **Respaldos y migraciones** | Migraciones versionadas con **Alembic** y exportación/importación segura de respaldos JSON con verificación **SHA-256** (compatible con versiones anteriores e incluye checkboxes opcionales para preferencias visuales y configuración de IA). |
| **Actualizador desde GitHub** | Aviso opcional y no obligatorio en la interfaz cuando hay nuevos commits en la rama configurada (`main` por defecto). Antes de actualizar genera un respaldo `pre_update_*.json`, avanza en `fast-forward` sin tocar `.env` ni `finanzas.db`, instala dependencias y corre Alembic. |

---

## Arquitectura y diagramas

### Arquitectura general

```mermaid
flowchart TB
    subgraph Client["Cliente (Navegador / PWA Android)"]
        UI["SPA Vanilla JS + CSS3 (26 widgets)"]
        MAN["Manifest PWA + Icono SVG"]
    end

    subgraph Server["Backend FastAPI (v1.7.0)"]
        API["12 Routers REST + /sistema/escritorio"]
        SVC["Capa de Servicios (reglas atómicas y negocio)"]
        ALM["Alembic (migraciones automáticas)"]
    end

    subgraph Storage["Persistencia local"]
        DB[("SQLite (finanzas.db)\n9 tablas + constraints")]
        DATA["user_data/\n(preferencias UI, caché, backups)"]
        PROMPT["prompts/sistema_financiero.md"]
        ENV[".env (secretos locales)"]
    end

    subgraph External["Servicios externos opcionales"]
        AI["Proveedor IA\n(Gemini / OpenAI / Ollama)"]
        DOLAR["DolarApi\n(cotizaciones)"]
        GH["GitHub\n(verificación de updates)"]
    end

    UI -->|"HTTP / JSON"| API
    MAN -.-> UI
    API --> SVC
    SVC --> DB
    SVC --> DATA
    SVC --> PROMPT
    ENV -.-> SVC
    ALM --> DB
    SVC -.->|"Opcional (timeout + fallback)"| AI
    SVC -.->|"Offline-first + caché"| DOLAR
    SVC -.->|"Opcional (no obligatorio)"| GH
```

### Modelo entidad-relación (SQLite — 9 tablas)

```mermaid
erDiagram
    cuentas {
        int id PK
        string nombre UK
        string tipo
        decimal saldo_actual
    }
    categorias {
        int id PK
        string nombre UK
    }
    transacciones {
        int id PK
        datetime fecha
        decimal monto
        string motivo
        string tipo
        int cuenta_id FK
        int categoria_id FK
    }
    transferencias {
        int id PK
        datetime fecha
        decimal monto
        string motivo
        int cuenta_origen_id FK
        int cuenta_destino_id FK
    }
    presupuestos {
        int id PK
        string mes_anio
        decimal monto_limite
        int categoria_id FK
    }
    configuracion_ia {
        int id PK
        bool activa
        string proveedor
        string modelo
        string url_base
        decimal temperatura
        int max_tokens
        text contexto_financiero
        datetime actualizado_en
    }
    ahorros {
        int id PK
        string nombre UK
        string descripcion
        string icono
        string color
        decimal monto_objetivo
        decimal monto_actual
        datetime creado_en
    }
    hitos_ahorro {
        int id PK
        int ahorro_id FK
        string titulo
        decimal monto_hito
        datetime alcanzado_en
    }
    movimientos_ahorro {
        int id PK
        int ahorro_id FK
        datetime fecha
        string tipo
        decimal monto
        string motivo
    }

    cuentas ||--o{ transacciones : "registra"
    categorias ||--o{ transacciones : "clasifica"
    cuentas ||--o{ transferencias : "origen"
    cuentas ||--o{ transferencias : "destino"
    categorias ||--o{ presupuestos : "limita"
    ahorros ||--o{ hitos_ahorro : "define"
    ahorros ||--o{ movimientos_ahorro : "registra"
```

### Flujos clave

```mermaid
sequenceDiagram
    actor U as Usuario
    participant FE as Frontend SPA
    participant BE as FastAPI + Servicios
    participant DB as SQLite
    participant EXT as Proveedor externo

    rect rgb(35, 50, 70)
        Note over U,DB: 1. Protección de ahorros al registrar un gasto
        U->>FE: Crea egreso mayor al saldo libre
        FE->>BE: POST /transacciones/
        BE->>DB: BEGIN IMMEDIATE y valida saldo libre vs ahorros
        BE-->>FE: HTTP 409 ADVERTENCIA_USO_AHORROS
        FE->>U: Muestra advertencia y pide confirmación
        U->>FE: Confirma uso de ahorros
        FE->>BE: POST /transacciones/ (confirmar_uso_ahorros=true)
        BE->>DB: Descuenta cuenta + registra USO_GASTO en ahorros
        BE-->>FE: HTTP 201 Created
    end

    rect rgb(35, 60, 50)
        Note over U,EXT: 2. Análisis financiero con IA (Zero-Breakage)
        U->>FE: Solicita diagnóstico financiero
        FE->>BE: POST /ia/analizar
        BE->>DB: Construye snapshot JSON (cuentas, flujo, presupuestos, ahorros)
        BE->>EXT: Envía prompt sistema_financiero.md + snapshot
        EXT-->>BE: Respuesta textual o error/timeout
        BE-->>FE: Diagnóstico o degradación controlada sin romper la app
    end

    rect rgb(55, 45, 65)
        Note over U,EXT: 3. Actualización opcional desde GitHub
        U->>FE: Pulsa "Actualizar servidor ahora"
        FE->>BE: POST /actualizaciones/aplicar
        BE->>DB: Genera respaldo pre_update_*.json en user_data/backups/
        BE->>EXT: git fetch + merge --ff-only (sin tocar .env ni finanzas.db)
        BE->>DB: Ejecuta migraciones Alembic pendientes
        BE-->>FE: Versión nueva y reinicio opcional
    end
```

### Diagrama de clases y componentes UML 2

![Diagrama de Clases y Componentes UML 2 — EconomyTracker v1.7.0](docs/diagramaUML2.svg)

---

## Instalación y uso diario (1 clic)

EconomyTracker está pensado para que abrirlo todos los días sea tan simple como cualquier programa de escritorio: **sin consola negra, con ventana propia tipo app, cierre automático al cerrar la ventana y modo portable** (`finanzas.db`, `.env` y `user_data/` viven junto al ejecutable).

### Windows

#### Opción A (recomendada): Ejecutable portable sin instalar Python

1. Descargá `EconomyTracker-Windows-x64.zip` desde la sección **Releases** de GitHub y descomprimilo en la carpeta que prefieras.
2. Hacé doble clic en **`EconomyTracker.exe`**.
   - Se abre en una ventana propia tipo aplicación (sin barra de direcciones ni consola negra).
   - Cuando cerrás la ventana, el servidor local se apaga automáticamente.
   - Si querés actualizar a una versión nueva, reemplazá solo `EconomyTracker.exe` conservando `finanzas.db`, `.env` y `user_data/`.

> Para usarlo como servidor en tu red local (LAN) desde el ejecutable, ejecutá `EconomyTracker.exe --servidor`.

#### Opción B: Lanzador de 1 clic desde el repositorio

1. Cloná o descargá el repositorio (`main`).
2. Hacé doble clic en **`Iniciar_EconomyTracker.vbs`**.
   - La primera vez prepara `venv`, instala dependencias y crea el acceso directo **`EconomyTracker`** en tu Escritorio.
   - A partir de ahí, hacé doble clic en el ícono del Escritorio para abrirla al instante.

<details>
<summary>Instalación manual por consola (avanzado)</summary>

```powershell
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

> Si PowerShell bloquea `Activate.ps1`, ejecutá primero: `Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process`.

</details>

---

### Linux

#### Opción A (recomendada): Ejecutable portable sin instalar Python

1. Descargá `EconomyTracker-Linux-x64.tar.gz` desde la sección **Releases** de GitHub y descomprimilo:
   ```bash
   tar -xzf EconomyTracker-Linux-x64.tar.gz -C EconomyTracker
   cd EconomyTracker
   chmod +x EconomyTracker
   ./EconomyTracker
   ```
   - Abre la ventana tipo app y se apaga sola al cerrarla. Todos tus datos quedan en esa misma carpeta.
   - Para modo servidor LAN: `./EconomyTracker --servidor`.

#### Opción B: Lanzador de 1 clic desde el repositorio

1. Cloná el repositorio (`main`) y ejecutá una sola vez:
   ```bash
   ./Iniciar_EconomyTracker.sh
   ```
   - Crea `venv`, instala dependencias y agrega **EconomyTracker** a tu menú de aplicaciones (`~/.local/share/applications/economytracker.desktop`).
   - En el uso diario podés abrirlo directamente desde el menú de aplicaciones sin usar la terminal.

<details>
<summary>Instalación manual por consola (avanzado)</summary>

```bash
# Debian / Ubuntu: sudo apt install -y python3 python3-venv python3-pip git
# Fedora:          sudo dnf install -y python3 python3-pip git
# Arch Linux:      sudo pacman -S --needed python git
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

</details>

---

### Android

#### Modo A (recomendado): App web instalable (PWA) conectada a tu PC o servidor

1. Dejá corriendo EconomyTracker en modo servidor (`EconomyTracker.exe --servidor`, Docker o `uvicorn main:app --host 0.0.0.0 --port 8000`).
2. Desde Chrome en Android entrá a la URL de tu servidor (ej.: `http://192.168.1.50:8000` o tu dirección de Tailscale/HTTPS).
3. Tocá el menú (`⋮`) → **"Instalar app"** o **"Agregar a la pantalla principal"**.

#### Modo B: Auto-hospedado en el celular con 1 comando + ícono de 1 toque

1. Instalá **Termux** y **Termux:Widget** desde **F-Droid** (no desde Play Store).
2. Abrí Termux y pegá **este único comando**:

```bash
curl -fsSL https://raw.githubusercontent.com/santiquir/Economy-Tracker/main/scripts/instalar_android.sh | bash
```

3. Mantené presionada la pantalla de inicio → **Widgets** → **Termux:Widget** y agregalo.
4. Para usarla todos los días, tocá **`EconomyTracker`** (levanta el servidor solo y abre la app) y **`Detener EconomyTracker`** cuando termines.

---

### Compilar tu propio ejecutable

Si preferís generar el binario portable localmente desde el código fuente:

- **Windows:** doble clic en `scripts\compilar_windows.bat`.
- **Linux:** `./scripts/compilar_linux.sh`.

El paquete listo para copiar a cualquier carpeta queda en `dist/EconomyTracker-Portable/`. Además, el workflow [build-executables.yml](.github/workflows/build-executables.yml) compila automáticamente ambos binarios y los adjunta a cada **Release** al publicar un tag `v*`.

---

## Montar un servidor

### Opción 1: Docker Compose

El repositorio incluye `Dockerfile`, `.dockerignore` y `docker-compose.yml` listos para producción doméstica.

1. Cloná el repositorio y prepará tu `.env` (opcional):

```bash
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
cp .env.example .env
```

2. Construí y levantá el contenedor:

```bash
docker compose up -d --build
```

3. Verificá el estado:

```bash
docker compose ps
docker compose logs -f
```

- La base SQLite (`finanzas.db`) y `user_data/` persisten en `./docker_data` del host.
- En Docker, la auto-actualización por Git viene desactivada por defecto (`ACTUALIZACIONES_PERMITIR_APLICAR=false` y `ET_DISABLE_SELF_RESTART=1`) para mantener inmutable el contenedor. Para actualizar una instalación en Docker:

```bash
git pull origin main
docker compose up -d --build
```

---

### Opción 2: Servidor nativo en red local (LAN)

1. Iniciá `uvicorn` escuchando en todas las interfaces de red:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

2. Averiguá la IP local de la máquina servidor:

- **Linux:** `hostname -I`
- **Windows (PowerShell):** `Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias, IPAddress`

3. Abrí el puerto `8000` en el firewall solo si corresponde a tu red privada:

- **Linux (`ufw`):**
  ```bash
  sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp
  ```
- **Windows (PowerShell como Administrador):**
  ```powershell
  New-NetFirewallRule -DisplayName "EconomyTracker LAN" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
  ```

4. Accedé desde cualquier PC o celular en la misma red usando `http://<IP_DEL_SERVIDOR>:8000`.

#### Inicio automático en Linux (`systemd`)

Creá `/etc/systemd/system/economytracker.service` ajustando usuario y ruta real:

```ini
[Unit]
Description=EconomyTracker FastAPI Server
After=network.target

[Service]
Type=simple
User=tu_usuario
WorkingDirectory=/ruta/a/Economy-Tracker
EnvironmentFile=-/ruta/a/Economy-Tracker/.env
ExecStart=/ruta/a/Economy-Tracker/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Luego activá el servicio:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now economytracker
```

> Si usás `systemd`, conviene poner `ET_DISABLE_SELF_RESTART=1` en `.env` para que el propio servicio gestione los reinicios de forma limpia.

#### Inicio automático en Windows

1. Creá un script `iniciar_economytracker.bat` en la carpeta del proyecto:
   ```bat
   @echo off
   cd /d "C:\ruta\a\Economy-Tracker"
   call venv\Scripts\activate.bat
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
2. Abrí el **Programador de tareas** (`taskschd.msc`), creá una tarea básica con desencadenador **"Al iniciar el equipo"** (o **"Al iniciar sesión"**) y como acción ejecutá `iniciar_economytracker.bat`.

---

### Acceso remoto seguro (Tailscale y Caddy HTTPS)

EconomyTracker está pensado como app personal *local-first* sin login de usuario propio. **No expongas el puerto `8000` directamente a Internet.** Elegí una de estas dos capas de seguridad:

#### Con Tailscale (red privada cifrada, sin abrir puertos)

1. Instalá [Tailscale](https://tailscale.com/) en tu servidor y en tus dispositivos (PC/Android).
2. Iniciá sesión en la misma cuenta en todos los equipos.
3. Accedé desde cualquier lugar usando la IP privada de Tailscale del servidor: `http://100.x.y.z:8000`.

#### Con Caddy (proxy inverso HTTPS + autenticación básica)

Si tenés un dominio apuntando a tu servidor, usá un `Caddyfile` con TLS automático y contraseña obligatoria:

```caddyfile
finanzas.tudominio.com {
    basic_auth {
        admin <hash_generado_con_caddy_hash_password>
    }
    reverse_proxy 127.0.0.1:8000
}
```

Generá el hash seguro con `caddy hash-password` y mantené `uvicorn` escuchando en `127.0.0.1:8000` para que solo Caddy acceda al backend.

---

### Actualizaciones opcionales desde GitHub

En **Ajustes → Actualizaciones**, EconomyTracker consulta periódicamente la rama configurada (`main` por defecto) en `santiquir/Economy-Tracker`. Si hay commits nuevos, muestra un aviso discreto que podés aplicar o ignorar.

- **Repositorio público:** no necesitás configurar ningún token.
- **Fork o repositorio privado:** agregá `GITHUB_TOKEN=<token_solo_lectura>` en el archivo `.env` del servidor (permiso *Contents: Read-only*), o configurá una *SSH Deploy Key* en el remoto `origin`. El token nunca se guarda en SQLite ni se expone en el navegador.
- **Respaldo automático:** cada actualización genera primero un respaldo en `user_data/backups/pre_update_*.json` y avanza únicamente en modo `fast-forward`, preservando `.env` y `finanzas.db`.

---

## Configuración y variables de entorno

Copiá `.env.example` como `.env` y ajustá solo las variables que necesites:

| Variable | Por defecto | Descripción |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./finanzas.db` | Cadena de conexión de SQLAlchemy. |
| `SQL_ECHO` | `true` (`false` en `.env.example` y Docker) | Muestra consultas SQL en consola si vale `true`. |
| `UI_DATA_DIR` | `user_data` | Directorio para preferencias visuales, caché de divisas y respaldos. |
| `IA_HABILITADA` | `true` | Habilita o deshabilita globalmente el módulo de IA. |
| `IA_PROVEEDOR` | `gemini` | Proveedor inicial: `gemini`, `openai_compatible` u `ollama`. |
| `IA_MODELO` | `gemini-3.5-flash-lite` | Modelo por defecto si no se personaliza en Ajustes. |
| `IA_API_KEY` | *(vacío)* | Clave de API (necesaria para Gemini u OpenAI-compatible). |
| `IA_URL_BASE` | *(vacío)* | URL base personalizada del proveedor. |
| `IA_TIMEOUT_SEGUNDOS` | `20` | Tiempo máximo de espera para llamadas a IA. |
| `IA_PROMPT_PATH` | *(vacío)* | Ruta alternativa al prompt maestro (`prompts/sistema_financiero.md`). |
| `GITHUB_TOKEN` | *(vacío)* | Token de solo lectura opcional para forks o repositorios privados. |
| `ACTUALIZACIONES_PERMITIR_APLICAR` | `true` (`false` en Docker) | Permite o bloquea aplicar actualizaciones automáticas vía Git. |
| `ET_DISABLE_SELF_RESTART` | `0` (`1` en Docker) | Ponelo en `1` si Docker, `systemd` o un supervisor reinicia el proceso. |
| `DOLARAPI_URL_BASE` | `https://dolarapi.com` | Base URL de cotizaciones de dólar. |
| `DOLARAPI_TIMEOUT_SEGUNDOS` | `4` | Timeout de red antes de usar caché offline. |
| `DOLARAPI_CACHE_TTL_SEGUNDOS` | `300` | Vigencia de caché de cotizaciones en segundos. |

### Configuración rápida de IA

La IA es **100% opcional**: si no la configurás o se cae el servicio, toda la app contable sigue funcionando normalmente.

| Proveedor | `IA_PROVEEDOR` | Modelo ejemplo | `IA_URL_BASE` | API Key |
| :--- | :--- | :--- | :--- | :--- |
| **Google Gemini** | `gemini` | `gemini-3.5-flash-lite` | `https://generativelanguage.googleapis.com/v1beta` | Sí (`IA_API_KEY`) |
| **OpenAI-compatible** | `openai_compatible` | `gpt-4o-mini` | `https://api.openai.com/v1` | Sí (`IA_API_KEY`) |
| **Ollama (local)** | `ollama` | `llama3.2` | `http://localhost:11434` | No |

Podés editar el archivo [prompts/sistema_financiero.md](prompts/sistema_financiero.md) para cambiar las instrucciones base, tono y reglas de análisis del asistente: los cambios se aplican **en caliente** en la siguiente consulta, sin reiniciar el servidor.

---

## Licencia

Distribuido bajo la licencia **MIT**. Consultá el archivo [LICENSE](LICENSE) para más detalles.

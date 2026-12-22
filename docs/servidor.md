# Montar un servidor y acceso remoto

[← Volver al README](../README.md) · [Índice de documentación](README.md) · [Configuración e IA →](configuracion-y-ia.md)

Podés alojar EconomyTracker en un servidor doméstico o VPS para acceder a tus finanzas desde cualquier computadora o celular.

---

## Tabla de contenidos

- [Opción 1: Docker Compose](#opción-1-docker-compose)
- [Opción 2: Servidor nativo en red local (LAN)](#opción-2-servidor-nativo-en-red-local-lan)
  - [Inicio automático en Linux (systemd)](#inicio-automático-en-linux-systemd)
  - [Inicio automático en Windows](#inicio-automático-en-windows)
- [Acceso remoto seguro (Tailscale y Caddy HTTPS)](#acceso-remoto-seguro-tailscale-y-caddy-https)
  - [Con Tailscale (sin abrir puertos)](#con-tailscale-sin-abrir-puertos)
  - [Con Caddy (HTTPS + autenticación básica)](#con-caddy-https--autenticación-básica)
- [Actualizaciones opcionales desde GitHub](#actualizaciones-opcionales-desde-github)

---

## Opción 1: Docker Compose

El repositorio incluye [`Dockerfile`](../Dockerfile), [`.dockerignore`](../.dockerignore) y [`docker-compose.yml`](../docker-compose.yml) listos para usar con usuario sin privilegios (`appuser`) y chequeo de salud (`HEALTHCHECK`).

1. Cloná el repositorio y copiá la plantilla de entorno (opcional):

```bash
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
cp .env.example .env
```

2. Construí e iniciá el contenedor en segundo plano:

```bash
docker compose up -d --build
```

3. Verificá el estado y los registros:

```bash
docker compose ps
docker compose logs -f
```

- **Persistencia:** `finanzas.db` y `user_data/` quedan guardados en `./docker_data` del host.
- **Actualización en Docker:** la auto-actualización por Git dentro del contenedor viene desactivada por defecto (`ACTUALIZACIONES_PERMITIR_APLICAR=false` y `ET_DISABLE_SELF_RESTART=1`) para mantener la imagen inmutable. Para actualizar:

```bash
git pull origin main
docker compose up -d --build
```

---

## Opción 2: Servidor nativo en red local (LAN)

1. Iniciá el servidor escuchando en todas las interfaces de red:
   - **Desde código fuente:**
     ```bash
     uvicorn main:app --host 0.0.0.0 --port 8000
     ```
   - **Desde el ejecutable portable:**
     ```bash
     ./EconomyTracker --servidor
     # En Windows: EconomyTracker.exe --servidor
     ```

2. Consultá la IP privada del equipo servidor:
   - **Linux:** `hostname -I`
   - **Windows (PowerShell):** `Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias, IPAddress`

3. Habilitá el puerto `8000` en el firewall únicamente para tu red privada:
   - **Linux (`ufw`):**
     ```bash
     sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp
     ```
   - **Windows (PowerShell como Administrador):**
     ```powershell
     New-NetFirewallRule -DisplayName "EconomyTracker LAN" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
     ```

4. Entrá desde cualquier navegador en tu misma red Wi-Fi/LAN a `http://<IP_DEL_SERVIDOR>:8000`.

### Inicio automático en Linux (`systemd`)

Creá `/etc/systemd/system/economytracker.service` ajustando tu usuario y la ruta real:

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

Activá el servicio:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now economytracker
```

> Si usás `systemd`, definí `ET_DISABLE_SELF_RESTART=1` en `.env` para que `systemd` gestione los reinicios de manera controlada.

### Inicio automático en Windows

1. Creá un archivo `iniciar_servidor.bat` en la carpeta del proyecto:
   ```bat
   @echo off
   cd /d "C:\ruta\a\Economy-Tracker"
   call venv\Scripts\activate.bat
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   *(O apuntá directamente a `EconomyTracker.exe --servidor` si usás la edición portable).*
2. Abrí el **Programador de tareas** (`taskschd.msc`), creá una tarea básica con desencadenador **"Al iniciar el equipo"** (o **"Al iniciar sesión"**) y seleccioná ese script como acción.

---

## Acceso remoto seguro (Tailscale y Caddy HTTPS)

EconomyTracker es una aplicación personal *local-first* sin sistema de usuarios multi-cuenta integrado. **No expongas el puerto `8000` directamente a Internet público.** Utilizá alguna de estas dos opciones:

### Con Tailscale (sin abrir puertos)

1. Instalá [Tailscale](https://tailscale.com/) en el servidor y en tus dispositivos (PC / Android).
2. Iniciá sesión con tu misma cuenta en cada dispositivo.
3. Conectate desde cualquier red usando la IP privada de Tailscale del servidor: `http://100.x.y.z:8000`.

### Con Caddy (HTTPS + autenticación básica)

Si contás con un dominio propio apuntando al servidor, configurá un `Caddyfile` con certificado TLS automático y autenticación HTTP obligatoria:

```caddyfile
finanzas.tudominio.com {
    basic_auth {
        admin <hash_generado_con_caddy_hash_password>
    }
    reverse_proxy 127.0.0.1:8000
}
```

Generá el hash con `caddy hash-password` y mantené `uvicorn` escuchando exclusivamente en `127.0.0.1:8000` para que todo el tráfico pase por Caddy.

---

## Actualizaciones opcionales desde GitHub

En **Ajustes → Actualizaciones**, el sistema verifica de forma periódica la rama configurada (`main` por defecto) en `santiquir/Economy-Tracker` y muestra un aviso no obligatorio cuando detecta novedades.

- **Repositorio público:** funciona sin configurar credenciales.
- **Fork o repositorio privado:** agregá `GITHUB_TOKEN=<token_solo_lectura>` en `.env` (permiso *Contents: Read-only*), o configurá una *SSH Deploy Key* en el remoto `origin`. El token jamás se almacena en SQLite ni se envía al navegador.
- **Actualización segura (instalaciones con Git):** antes de actualizar crea un respaldo completo en `user_data/backups/pre_update_*.json`, avanza solo en modo `fast-forward` sin tocar `.env` ni `finanzas.db`, actualiza dependencias y aplica migraciones Alembic pendientes.
- **Ejecutables portables y Docker:** consultan la versión publicada en GitHub en modo solo aviso y ofrecen acceso directo a **GitHub Releases**.

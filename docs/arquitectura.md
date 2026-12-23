# Arquitectura y Diagramas del Sistema

[← Volver al README](../README.md) · [Índice de documentación](README.md) · [← Configuración e IA](configuracion-y-ia.md)

Documento técnico de arquitectura, modelo de datos y flujos principales de **EconomyTracker (`v1.8.0`)**.

---

## Tabla de contenidos

- [Resumen del stack y capas](#resumen-del-stack-y-capas)
- [Diagrama de arquitectura general](#diagrama-de-arquitectura-general)
- [Modelo entidad-relación (SQLite — 9 tablas)](#modelo-entidad-relación-sqlite--9-tablas)
- [Flujos de secuencia principales](#flujos-de-secuencia-principales)
- [Diagrama de clases y componentes UML 2](#diagrama-de-clases-y-componentes-uml-2)

---

## Resumen del stack y capas

- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2.0 (tipado declarativo `Mapped`), Pydantic v2 y Alembic (`render_as_batch=True` para SQLite).
- **Persistencia:** SQLite local (`finanzas.db`) con `PRAGMA foreign_keys=ON`, `busy_timeout=5000`, actualizaciones atómicas de saldo en SQL y transacciones `BEGIN IMMEDIATE` en operaciones críticas; archivos JSON atómicos en `user_data/` para preferencias visuales, caché offline de divisas y respaldos rotativos.
- **Frontend:** SPA modular en **HTML5 + CSS3 + JavaScript ES6 Vanilla**, sin frameworks ni CDNs externos, con gráficos SVG propios, íconos vectoriales monocromáticos (`static/js/icons.js`), pizarra 2D de 26 widgets redimensionables y manifiesto PWA instalable.
- **Modo Escritorio Portable:** `rutas.py` desacopla los activos internos de solo lectura (`bundle`) de los datos del usuario (`portable`), mientras `launcher.py` y `/sistema/escritorio/*` (SSE + beacon loopback) gestionan instancia única, ventana `--app` y apagado automático al cerrar la ventana.

---

## Diagrama de arquitectura general

```mermaid
flowchart TB
    subgraph Client["Cliente (Ventana App / Navegador / PWA Android)"]
        UI["SPA Vanilla JS + CSS3 (26 widgets + SVG icons)"]
        MAN["Manifest PWA + Iconos SVG/ICO"]
    end

    subgraph Server["Backend FastAPI (v1.8.0)"]
        LAUNCH["launcher.py + rutas.py (Escritorio / Portable / LAN)"]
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
        GH["GitHub\n(avisos y updates)"]
    end

    LAUNCH --> API
    UI -->|"HTTP / JSON + SSE local"| API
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

---

## Modelo entidad-relación (SQLite — 9 tablas)

```mermaid
erDiagram
    cuentas {
        int id PK
        string nombre UK
        string tipo
        string moneda
        string referencia_cotizacion
        bool incluir_en_patrimonio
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

---

## Flujos de secuencia principales

```mermaid
sequenceDiagram
    actor U as Usuario
    participant FE as Frontend SPA
    participant BE as FastAPI + Servicios
    participant DB as SQLite
    participant EXT as Proveedor externo

    rect rgb(30, 36, 46)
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

    rect rgb(28, 42, 36)
        Note over U,EXT: 2. Análisis financiero con IA (Zero-Breakage)
        U->>FE: Solicita diagnóstico financiero
        FE->>BE: POST /ia/analizar
        BE->>DB: Construye snapshot JSON (cuentas, flujo, presupuestos, ahorros)
        BE->>EXT: Envía prompt sistema_financiero.md + snapshot
        EXT-->>BE: Respuesta textual o error/timeout
        BE-->>FE: Diagnóstico o degradación controlada sin romper la app
    end

    rect rgb(38, 34, 46)
        Note over U,EXT: 3. Actualización opcional desde GitHub
        U->>FE: Pulsa "Actualizar servidor ahora"
        FE->>BE: POST /actualizaciones/aplicar
        BE->>DB: Genera respaldo pre_update_*.json en user_data/backups/
        BE->>EXT: git fetch + merge --ff-only (sin tocar .env ni finanzas.db)
        BE->>DB: Ejecuta migraciones Alembic pendientes
        BE-->>FE: Versión nueva y reinicio opcional
    end
```

---

## Diagrama de clases y componentes UML 2

![Diagrama de Clases y Componentes UML 2 — EconomyTracker v1.7.0](diagramaUML2.svg)

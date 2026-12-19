// static/js/views/ajustes.js
import { api } from "/static/js/api.js";
import {
  escapeHtml,
  formatearFechaHoraLocal,
  formatearMoneda,
} from "/static/js/format.js";
import {
  aplicarPreferenciasVisuales,
  PRESETS_UI,
  validarUrlMediaCliente,
} from "/static/js/theme.js";

const GRUPOS_COLORES = [
  {
    titulo: "Fondos y Superficies",
    campos: [
      ["bg_app", "Fondo general"],
      ["bg_sidebar", "Barra lateral"],
      ["bg_surface", "Tarjetas / Paneles"],
      ["bg_elevated", "Campos / Elementos"],
      ["border", "Bordes"],
    ],
  },
  {
    titulo: "Textos y Botones",
    campos: [
      ["text_primary", "Texto principal"],
      ["text_secondary", "Texto secundario"],
      ["accent", "Color primario / Botón"],
      ["btn_secondary_bg", "Botón secundario (fondo)"],
      ["btn_secondary_text", "Botón secundario (texto)"],
    ],
  },
  {
    titulo: "Semántica Financiera",
    campos: [
      ["ingreso", "Ingresos / Positivo"],
      ["egreso", "Egresos / Alertas críticas"],
      ["alerta", "Advertencias / Límite cercano"],
    ],
  },
];

const ICONOS_RAPIDOS = ["₿", "$", "◈", "⚡", "🏦", "💎", "🚀", "📈"];

const MODELO_SUGERIDO_PROVEEDOR = {
  gemini: "gemini-3.5-flash-lite",
  openai_compatible: "gpt-4o-mini",
  ollama: "llama3.2",
};

const URL_PLACEHOLDER_PROVEEDOR = {
  gemini: "https://generativelanguage.googleapis.com",
  openai_compatible: "https://api.openai.com/v1",
  ollama: "http://127.0.0.1:11434",
};

function leerArchivoComoDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("No se pudo leer el archivo seleccionado."));
    reader.readAsDataURL(file);
  });
}

function clonar(obj) {
  return JSON.parse(JSON.stringify(obj));
}

export async function renderAjustes(container, ctx) {
  const { state } = ctx;
  const tabActiva = state.ajustesTab || "apariencia";

  if (!state.preferencias) {
    container.innerHTML = `<div class="loading-box">Cargando ajustes...</div>`;
    try {
      await ctx.recargarPreferencias();
    } catch (err) {
      container.innerHTML = `
        <div class="card empty-state">
          <p class="text-egreso">${escapeHtml(err.message || "No se pudieron cargar las preferencias.")}</p>
          <button type="button" class="btn btn-primary" id="btn-reintentar-prefs">Reintentar</button>
        </div>
      `;
      container.querySelector("#btn-reintentar-prefs")?.addEventListener("click", () => renderAjustes(container, ctx));
      return;
    }
  }

  const prefs = state.preferencias;

  const hayUpdate = Boolean(state.estadoActualizacion?.actualizacion_disponible);

  container.innerHTML = `
    <div class="view-header">
      <div class="tabs" id="ajustes-tabs">
        <button type="button" class="tab-btn ${tabActiva === "apariencia" ? "active" : ""}" data-tab="apariencia">Apariencia y Colores</button>
        <button type="button" class="tab-btn ${tabActiva === "marca" ? "active" : ""}" data-tab="marca">Identidad y Marca</button>
        <button type="button" class="tab-btn ${tabActiva === "ia" ? "active" : ""}" data-tab="ia">Inteligencia Artificial</button>
        <button type="button" class="tab-btn ${tabActiva === "utilidades" ? "active" : ""}" data-tab="utilidades">Utilidades y Respaldo</button>
        <button type="button" class="tab-btn ${tabActiva === "actualizaciones" ? "active" : ""}" data-tab="actualizaciones">
          Actualizaciones${hayUpdate ? ` <span class="badge badge-alerta" style="margin-left:4px;">Nueva</span>` : ""}
        </button>
      </div>
    </div>
    <div id="ajustes-panel"></div>
  `;

  container.querySelectorAll("#ajustes-tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.ajustesTab = btn.dataset.tab;
      renderAjustes(container, ctx);
    });
  });

  const panel = container.querySelector("#ajustes-panel");

  if (tabActiva === "apariencia") {
    await renderTabApariencia(panel, prefs, ctx);
  } else if (tabActiva === "marca") {
    renderTabMarca(panel, prefs, ctx);
  } else if (tabActiva === "ia") {
    await renderTabIA(panel, ctx);
  } else if (tabActiva === "actualizaciones") {
    await renderTabActualizaciones(panel, ctx);
  } else {
    renderTabUtilidades(panel, prefs, ctx);
  }
}

async function renderTabApariencia(panel, prefsServer, ctx) {
  const borrador = clonar(prefsServer);
  const modoEdit = borrador.modo === "light" ? "light" : "dark";
  const clavePaleta = modoEdit === "light" ? "colores_claro" : "colores_oscuro";
  const paleta = borrador[clavePaleta];
  const est = borrador.estilo;

  panel.innerHTML = `
    <div class="stack-list" style="gap:18px;">
      <!-- Presets en 1 clic -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Estilos Base (1 clic)</h2>
            <span class="card-subtitle">Punto de partida editable sin riesgo de romper el diseño</span>
          </div>
          <div class="tabs" id="aj-modo-tabs">
            <button type="button" class="tab-btn ${modoEdit === "dark" ? "active" : ""}" data-modo="dark">Modo Oscuro</button>
            <button type="button" class="tab-btn ${modoEdit === "light" ? "active" : ""}" data-modo="light">Modo Claro</button>
          </div>
        </div>
        <div class="preset-cards">
          ${Object.entries(PRESETS_UI)
            .map(([key, p]) => {
              const pal = modoEdit === "light" ? p.colores_claro : p.colores_oscuro;
              return `
                <button type="button" class="preset-card ${borrador.preset === key ? "active" : ""}" data-preset="${key}">
                  <strong>${escapeHtml(p.nombre)}</strong>
                  <span class="card-subtitle">${escapeHtml(p.descripcion)}</span>
                  <div class="preset-swatches">
                    <span style="background:${pal.bg_app}"></span>
                    <span style="background:${pal.bg_surface}"></span>
                    <span style="background:${pal.accent}"></span>
                    <span style="background:${pal.ingreso}"></span>
                    <span style="background:${pal.egreso}"></span>
                  </div>
                </button>
              `;
            })
            .join("")}
        </div>
      </section>

      <!-- Tipografía, Sombras y Fondo -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Tipografía, Sombras y Fondo</h2>
            <span class="card-subtitle">Vista previa instantánea en vivo</span>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label for="aj-fuente">Tipografía</label>
            <select id="aj-fuente" class="input">
              <option value="moderna" ${est.fuente === "moderna" ? "selected" : ""}>Moderna (Sans-Serif)</option>
              <option value="tecnologica" ${est.fuente === "tecnologica" ? "selected" : ""}>Tecnológica (Monoespaciada)</option>
              <option value="editorial" ${est.fuente === "editorial" ? "selected" : ""}>Clásica / Editorial (Serif)</option>
              <option value="geometrica" ${est.fuente === "geometrica" ? "selected" : ""}>Geométrica Limpia</option>
            </select>
          </div>
          <div class="form-field">
            <label for="aj-sombras">Estilo de sombras</label>
            <select id="aj-sombras" class="input">
              <option value="ninguna" ${est.sombras === "ninguna" ? "selected" : ""}>Sin sombras (Minimalista)</option>
              <option value="suave" ${est.sombras === "suave" ? "selected" : ""}>Suave (Fintech)</option>
              <option value="profunda" ${est.sombras === "profunda" ? "selected" : ""}>Profunda (Elevada)</option>
              <option value="glow" ${est.sombras === "glow" ? "selected" : ""}>Resplandor / Glow (Tech)</option>
            </select>
          </div>

          <div class="form-field">
            <label for="aj-tamano">Tamaño de texto: <strong id="lbl-tamano">${est.tamano_fuente}px</strong></label>
            <input id="aj-tamano" type="range" min="12" max="17" step="1" value="${est.tamano_fuente}">
          </div>
          <div class="form-field">
            <label for="aj-radio">Redondeo de esquinas: <strong id="lbl-radio">${est.radio_bordes}px</strong></label>
            <input id="aj-radio" type="range" min="0" max="24" step="1" value="${est.radio_bordes}">
          </div>

          <div class="form-field full">
            <label for="aj-fondo-url">Imagen de fondo (URL externa o subí una imagen desde tu dispositivo)</label>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <input id="aj-fondo-url" type="text" maxlength="300" class="input" style="flex:1;min-width:200px;"
                     value="${escapeHtml(est.fondo_imagen_url || "")}"
                     placeholder="https://... o subí un archivo PNG/JPG/WEBP/GIF">
              <label class="btn btn-secondary" style="cursor:pointer;">
                📁 Subir fondo
                <input id="aj-fondo-file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" class="hidden">
              </label>
              <button type="button" class="btn btn-danger" id="aj-fondo-quitar">Quitar fondo</button>
            </div>
          </div>

          <div class="form-field">
            <label for="aj-velo">Oscurecimiento sobre fondo: <strong id="lbl-velo">${est.fondo_velo_opacidad}%</strong></label>
            <input id="aj-velo" type="range" min="0" max="95" step="5" value="${est.fondo_velo_opacidad}">
          </div>
          <div class="form-field">
            <label for="aj-opacidad">Opacidad de tarjetas: <strong id="lbl-opacidad">${est.tarjetas_opacidad}%</strong></label>
            <input id="aj-opacidad" type="range" min="55" max="100" step="5" value="${est.tarjetas_opacidad}">
          </div>
          <div class="form-field full">
            <label for="aj-blur">Efecto cristal (Blur): <strong id="lbl-blur">${est.tarjetas_blur}px</strong></label>
            <input id="aj-blur" type="range" min="0" max="24" step="2" value="${est.tarjetas_blur}">
          </div>
        </div>
      </section>

      <!-- Paleta Completa -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Paleta de Colores (${modoEdit === "light" ? "Modo Claro" : "Modo Oscuro"})</h2>
            <span class="card-subtitle">Editá cada color libremente; el texto sobre botones primarios ajusta su contraste solo</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="aj-reset-paleta">Restablecer colores del modo</button>
        </div>

        <div class="stack-list" style="gap:16px;">
          ${GRUPOS_COLORES.map(
            (g) => `
            <div>
              <div class="card-subtitle" style="margin-bottom:8px;font-weight:700;">${escapeHtml(g.titulo)}</div>
              <div class="color-picker-grid">
                ${g.campos
                  .map(
                    ([key, label]) => `
                  <div class="color-control">
                    <label for="col-${key}">${escapeHtml(label)}</label>
                    <div class="color-inputs">
                      <input type="color" id="col-${key}" data-color-key="${key}" value="${escapeHtml(paleta[key])}">
                      <input type="text" class="color-hex-input" data-hex-key="${key}" maxlength="7" value="${escapeHtml(paleta[key])}" aria-label="${escapeHtml(label)} hex">
                    </div>
                  </div>
                `
                  )
                  .join("")}
              </div>
            </div>
          `
          ).join("")}
        </div>

        <div class="form-actions" style="margin-top:18px;">
          <button type="button" class="btn btn-primary" id="aj-guardar-apariencia">Guardar apariencia</button>
        </div>
      </section>
    </div>
  `;

  // Cambio rápido de modo dark/light
  panel.querySelectorAll("#aj-modo-tabs button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const nuevoModo = btn.dataset.modo;
      try {
        await ctx.guardarPreferencias({ modo: nuevoModo });
        renderTabApariencia(panel, ctx.state.preferencias, ctx);
      } catch (err) {
        ctx.toast(err.message, "error");
      }
    });
  });

  // Aplicar Preset de 1 clic
  panel.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const key = btn.dataset.preset;
      const presetObj = PRESETS_UI[key];
      if (!presetObj) return;
      const nuevoEstilo = {
        ...ctx.state.preferencias.estilo,
        ...presetObj.estilo,
      };
      try {
        await ctx.guardarPreferencias({
          preset: key,
          colores_oscuro: clonar(presetObj.colores_oscuro),
          colores_claro: clonar(presetObj.colores_claro),
          estilo: nuevoEstilo,
        });
        ctx.toast(`Estilo "${presetObj.nombre}" aplicado.`, "success");
        renderTabApariencia(panel, ctx.state.preferencias, ctx);
      } catch (err) {
        ctx.toast(err.message, "error");
      }
    });
  });

  // Vista previa en vivo de controles de estilo sobre borrador aislado
  const previewEstilo = () => {
    borrador.preset = "personalizado";
    borrador.estilo.fuente = panel.querySelector("#aj-fuente").value;
    borrador.estilo.sombras = panel.querySelector("#aj-sombras").value;
    borrador.estilo.tamano_fuente = Number(panel.querySelector("#aj-tamano").value);
    borrador.estilo.radio_bordes = Number(panel.querySelector("#aj-radio").value);
    borrador.estilo.fondo_velo_opacidad = Number(panel.querySelector("#aj-velo").value);
    borrador.estilo.tarjetas_opacidad = Number(panel.querySelector("#aj-opacidad").value);
    borrador.estilo.tarjetas_blur = Number(panel.querySelector("#aj-blur").value);

    panel.querySelector("#lbl-tamano").textContent = `${borrador.estilo.tamano_fuente}px`;
    panel.querySelector("#lbl-radio").textContent = `${borrador.estilo.radio_bordes}px`;
    panel.querySelector("#lbl-velo").textContent = `${borrador.estilo.fondo_velo_opacidad}%`;
    panel.querySelector("#lbl-opacidad").textContent = `${borrador.estilo.tarjetas_opacidad}%`;
    panel.querySelector("#lbl-blur").textContent = `${borrador.estilo.tarjetas_blur}px`;
    aplicarPreferenciasVisuales(borrador);
  };

  ["#aj-fuente", "#aj-sombras", "#aj-tamano", "#aj-radio", "#aj-velo", "#aj-opacidad", "#aj-blur"].forEach(
    (sel) => {
      panel.querySelector(sel).addEventListener("input", previewEstilo);
    }
  );

  // Sync de color pickers <-> hex input con vista previa en vivo
  panel.querySelectorAll("[data-color-key]").forEach((picker) => {
    const key = picker.dataset.colorKey;
    const hexInp = panel.querySelector(`[data-hex-key="${key}"]`);
    picker.addEventListener("input", () => {
      hexInp.value = picker.value;
      borrador.preset = "personalizado";
      borrador[clavePaleta][key] = picker.value;
      aplicarPreferenciasVisuales(borrador);
    });
    hexInp.addEventListener("input", () => {
      const val = hexInp.value.trim();
      if (/^#[0-9a-fA-F]{6}$/.test(val)) {
        picker.value = val;
        borrador.preset = "personalizado";
        borrador[clavePaleta][key] = val;
        aplicarPreferenciasVisuales(borrador);
      }
    });
  });

  // Subir imagen de fondo
  panel.querySelector("#aj-fondo-file").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const dataUrl = await leerArchivoComoDataUrl(file);
      const res = await api.subirImagenUI("fondo", dataUrl);
      await ctx.recargarPreferencias();
      borrador.estilo.fondo_imagen_url = res.url;
      panel.querySelector("#aj-fondo-url").value = res.url;
      aplicarPreferenciasVisuales(borrador);
      ctx.toast("Imagen de fondo subida y aplicada.", "success");
    } catch (err) {
      ctx.toast(err.message, "error");
    } finally {
      e.target.value = "";
    }
  });

  panel.querySelector("#aj-fondo-quitar").addEventListener("click", async () => {
    try {
      await ctx.guardarPreferencias({
        estilo: { ...borrador.estilo, fondo_imagen_url: null },
      });
      borrador.estilo.fondo_imagen_url = null;
      panel.querySelector("#aj-fondo-url").value = "";
      aplicarPreferenciasVisuales(borrador);
      ctx.toast("Imagen de fondo quitada.", "info");
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });

  panel.querySelector("#aj-reset-paleta").addEventListener("click", async () => {
    const base = PRESETS_UI.moderno[clavePaleta];
    try {
      await ctx.guardarPreferencias({
        preset: "personalizado",
        [clavePaleta]: clonar(base),
      });
      ctx.toast("Colores del modo restablecidos.", "info");
      renderTabApariencia(panel, ctx.state.preferencias, ctx);
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });

  panel.querySelector("#aj-guardar-apariencia").addEventListener("click", async () => {
    const urlFondo = panel.querySelector("#aj-fondo-url").value.trim();
    try {
      await ctx.guardarPreferencias({
        preset: borrador.preset,
        [clavePaleta]: clonar(borrador[clavePaleta]),
        estilo: {
          ...borrador.estilo,
          fondo_imagen_url: urlFondo === "" ? null : urlFondo,
        },
      });
      ctx.toast("Apariencia guardada en el servidor.", "success");
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });
}

function renderTabMarca(panel, prefs, ctx) {
  const m = prefs.marca;
  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Identidad Visual (Título y Logo)</h2>
          <span class="card-subtitle">Personalizá el encabezado de la barra lateral y pestaña del navegador</span>
        </div>
      </div>

      <form id="form-marca" style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap;">
          <div id="marca-logo-preview" class="brand-logo-preview"></div>
          <div>
            <strong id="marca-prev-titulo">${escapeHtml(m.titulo)}</strong>
            <div class="card-subtitle" id="marca-prev-sub">${escapeHtml(m.subtitulo || "")}</div>
          </div>
        </div>

        <div class="form-grid">
          <div class="form-field">
            <label for="m-titulo">Título principal</label>
            <input id="m-titulo" type="text" maxlength="40" class="input" value="${escapeHtml(m.titulo)}" required>
          </div>
          <div class="form-field">
            <label for="m-subtitulo">Subtítulo</label>
            <input id="m-subtitulo" type="text" maxlength="60" class="input" value="${escapeHtml(m.subtitulo || "")}">
          </div>
          <div class="form-field">
            <label for="m-logo-tipo">Tipo de logo</label>
            <select id="m-logo-tipo" class="input">
              <option value="icono" ${m.logo_tipo === "icono" ? "selected" : ""}>Ícono / Iniciales</option>
              <option value="imagen" ${m.logo_tipo === "imagen" ? "selected" : ""}>Imagen personalizada</option>
            </select>
          </div>
          <div class="form-field" id="m-icono-wrap">
            <label for="m-icono">Ícono o iniciales (1-4 caracteres)</label>
            <input id="m-icono" type="text" maxlength="4" class="input" value="${escapeHtml(m.logo_icono)}" required>
          </div>
        </div>

        <div class="chips-row" id="m-iconos-chips">
          ${ICONOS_RAPIDOS.map((ic) => `<button type="button" class="chip-btn" data-ic="${escapeHtml(ic)}">${escapeHtml(ic)}</button>`).join("")}
        </div>

        <div class="form-field" id="m-imagen-wrap">
          <label for="m-imagen-url">URL de imagen del logo o subí un archivo (PNG, JPG, WEBP, GIF)</label>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <input id="m-imagen-url" type="text" maxlength="300" class="input" style="flex:1;min-width:200px;"
                   value="${escapeHtml(m.logo_imagen_url || "")}"
                   placeholder="https://... o imagen subida">
            <label class="btn btn-secondary" style="cursor:pointer;">
              📁 Subir logo
              <input id="m-imagen-file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" class="hidden">
            </label>
          </div>
        </div>

        <div class="form-actions">
          <button type="submit" class="btn btn-primary">Guardar identidad</button>
        </div>
      </form>
    </section>
  `;

  const inpTitulo = panel.querySelector("#m-titulo");
  const inpSub = panel.querySelector("#m-subtitulo");
  const selTipo = panel.querySelector("#m-logo-tipo");
  const inpIcono = panel.querySelector("#m-icono");
  const inpImgUrl = panel.querySelector("#m-imagen-url");
  const prevBox = panel.querySelector("#marca-logo-preview");

  const actualizarPreviewMarca = () => {
    const tipo = selTipo.value;
    panel.querySelector("#m-icono-wrap").classList.toggle("hidden", tipo !== "icono");
    panel.querySelector("#m-iconos-chips").classList.toggle("hidden", tipo !== "icono");
    panel.querySelector("#m-imagen-wrap").classList.toggle("hidden", tipo !== "imagen");

    panel.querySelector("#marca-prev-titulo").textContent = inpTitulo.value.trim() || "EconomyTracker";
    panel.querySelector("#marca-prev-sub").textContent = inpSub.value.trim();

    prevBox.replaceChildren();
    const logoUrl = validarUrlMediaCliente(inpImgUrl.value);
    if (tipo === "imagen" && logoUrl) {
      const img = document.createElement("img");
      img.src = logoUrl;
      img.alt = "Logo";
      img.addEventListener("error", () => {
        prevBox.replaceChildren();
        prevBox.textContent = inpIcono.value || "₿";
      });
      prevBox.appendChild(img);
    } else {
      prevBox.textContent = inpIcono.value || "₿";
    }
  };

  actualizarPreviewMarca();
  [inpTitulo, inpSub, selTipo, inpIcono, inpImgUrl].forEach((el) =>
    el.addEventListener("input", actualizarPreviewMarca)
  );
  selTipo.addEventListener("change", actualizarPreviewMarca);

  panel.querySelectorAll("#m-iconos-chips button").forEach((btn) => {
    btn.addEventListener("click", () => {
      inpIcono.value = btn.dataset.ic || "₿";
      actualizarPreviewMarca();
    });
  });

  panel.querySelector("#m-imagen-file").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const dataUrl = await leerArchivoComoDataUrl(file);
      const res = await api.subirImagenUI("logo", dataUrl);
      inpImgUrl.value = res.url;
      selTipo.value = "imagen";
      await ctx.recargarPreferencias();
      actualizarPreviewMarca();
      ctx.toast("Logo subido y aplicado.", "success");
    } catch (err) {
      ctx.toast(err.message, "error");
    } finally {
      e.target.value = "";
    }
  });

  panel.querySelector("#form-marca").addEventListener("submit", async (e) => {
    e.preventDefault();
    const imgUrl = inpImgUrl.value.trim();
    try {
      await ctx.guardarPreferencias({
        marca: {
          titulo: inpTitulo.value.trim(),
          subtitulo: inpSub.value.trim(),
          logo_tipo: selTipo.value,
          logo_icono: inpIcono.value.trim() || "₿",
          logo_imagen_url: imgUrl === "" ? null : imgUrl,
        },
      });
      ctx.toast("Identidad visual guardada.", "success");
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });
}

async function renderTabIA(panel, ctx) {
  panel.innerHTML = `<div class="loading-box">Cargando configuración de IA...</div>`;
  let estado;
  let config;
  try {
    [estado, config] = await Promise.all([api.estadoIA(), api.configuracionIA()]);
    ctx.state.estadoIA = estado;
    ctx.actualizarIndicadorIA();
  } catch (err) {
    panel.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message)}</div>`;
    return;
  }

  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Configuración de Inteligencia Artificial</h2>
          <span class="card-subtitle">${escapeHtml(estado.detalle)} · Biblia: ${escapeHtml(estado.ruta_prompt_base)}</span>
        </div>
        <span class="badge ${config.api_key_configurada ? "badge-ingreso" : "badge-neutral"}">
          ${config.api_key_configurada ? "IA_API_KEY detectada" : "Sin IA_API_KEY"}
        </span>
      </div>

      <form id="form-ia-config" style="display:flex;flex-direction:column;gap:12px;">
        <div class="switch-row">
          <div>
            <strong>Activar análisis con IA</strong>
            <div class="card-subtitle">Podés apagarla en cualquier momento sin afectar el sistema</div>
          </div>
          <label class="switch">
            <input type="checkbox" id="cfg-activa" ${config.activa ? "checked" : ""}>
            <span class="switch-slider"></span>
          </label>
        </div>

        <div class="form-grid">
          <div class="form-field">
            <label for="cfg-proveedor">Proveedor</label>
            <select id="cfg-proveedor" class="input">
              <option value="gemini" ${config.proveedor === "gemini" ? "selected" : ""}>Google Gemini</option>
              <option value="openai_compatible" ${config.proveedor === "openai_compatible" ? "selected" : ""}>OpenAI / Groq / OpenRouter (compatible)</option>
              <option value="ollama" ${config.proveedor === "ollama" ? "selected" : ""}>Ollama local (sin API Key)</option>
            </select>
          </div>
          <div class="form-field">
            <label for="cfg-modelo">Modelo</label>
            <input id="cfg-modelo" type="text" maxlength="100" class="input" value="${escapeHtml(config.modelo)}" required>
          </div>
          <div class="form-field full">
            <label for="cfg-url">URL base (opcional — vacío usa la oficial)</label>
            <input id="cfg-url" type="url" maxlength="255" class="input"
                   value="${escapeHtml(config.url_base || "")}"
                   placeholder="${escapeHtml(URL_PLACEHOLDER_PROVEEDOR[config.proveedor] || "")}">
          </div>
          <div class="form-field">
            <label for="cfg-temp">Temperatura (0.00 - 2.00)</label>
            <input id="cfg-temp" type="number" step="0.01" min="0" max="2" class="input" value="${escapeHtml(config.temperatura)}" required>
          </div>
          <div class="form-field">
            <label for="cfg-tokens">Máx. tokens (64 - 8192)</label>
            <input id="cfg-tokens" type="number" step="1" min="64" max="8192" class="input" value="${escapeHtml(config.max_tokens)}" required>
          </div>
          <div class="form-field full">
            <label for="cfg-contexto">Contexto financiero personal</label>
            <textarea id="cfg-contexto" class="input" maxlength="10000" placeholder="Ej. Cobro a principio de mes, quiero ahorrar un 20%.">${escapeHtml(config.contexto_financiero || "")}</textarea>
          </div>
        </div>

        <div class="form-actions">
          <a href="#ia" class="btn btn-secondary">Ir al Asistente IA</a>
          <button type="submit" class="btn btn-primary">Guardar configuración IA</button>
        </div>
      </form>
    </section>
  `;

  const chkActiva = panel.querySelector("#cfg-activa");
  chkActiva.addEventListener("change", async () => {
    try {
      await api.actualizarConfiguracionIA({ activa: chkActiva.checked });
      ctx.toast(chkActiva.checked ? "IA activada." : "IA desactivada.", "info");
      await renderTabIA(panel, ctx);
    } catch (err) {
      chkActiva.checked = !chkActiva.checked;
      ctx.toast(err.message, "error");
    }
  });

  const selProveedor = panel.querySelector("#cfg-proveedor");
  const inpModelo = panel.querySelector("#cfg-modelo");
  const inpUrl = panel.querySelector("#cfg-url");
  selProveedor.addEventListener("change", () => {
    const prov = selProveedor.value;
    inpModelo.value = MODELO_SUGERIDO_PROVEEDOR[prov] || inpModelo.value;
    inpUrl.placeholder = URL_PLACEHOLDER_PROVEEDOR[prov] || "";
  });

  panel.querySelector("#form-ia-config").addEventListener("submit", async (e) => {
    e.preventDefault();
    const rawUrl = inpUrl.value.trim();
    try {
      await api.actualizarConfiguracionIA({
        activa: chkActiva.checked,
        proveedor: selProveedor.value,
        modelo: inpModelo.value.trim(),
        url_base: rawUrl === "" ? null : rawUrl,
        temperatura: panel.querySelector("#cfg-temp").value,
        max_tokens: Number(panel.querySelector("#cfg-tokens").value),
        contexto_financiero: panel.querySelector("#cfg-contexto").value.trim(),
      });
      ctx.toast("Configuración de IA guardada.", "success");
      await renderTabIA(panel, ctx);
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });
}

function renderTabUtilidades(panel, prefs, ctx) {
  const { state } = ctx;
  const u = prefs.utilidades;

  const optsCuentas = state.cuentas
    .map(
      (c) =>
        `<option value="${c.id}" ${u.cuenta_predeterminada_id === c.id ? "selected" : ""}>${escapeHtml(c.nombre)}</option>`
    )
    .join("");
  const optsCats = state.categorias
    .map(
      (c) =>
        `<option value="${c.id}" ${u.categoria_predeterminada_id === c.id ? "selected" : ""}>${escapeHtml(c.nombre)}</option>`
    )
    .join("");

  panel.innerHTML = `
    <div class="grid-2">
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Preferencias de Uso</h2>
            <span class="card-subtitle">Agilizá la carga diaria y protegete en público</span>
          </div>
        </div>

        <form id="form-utilidades" style="display:flex;flex-direction:column;gap:12px;">
          <div class="form-field">
            <label for="u-moneda">Moneda principal</label>
            <select id="u-moneda" class="input">
              <option value="ARS" ${u.moneda === "ARS" ? "selected" : ""}>ARS ($)</option>
              <option value="USD" ${u.moneda === "USD" ? "selected" : ""}>USD (US$)</option>
              <option value="EUR" ${u.moneda === "EUR" ? "selected" : ""}>EUR (€)</option>
            </select>
          </div>

          <div class="form-field">
            <label for="u-cta-def">Cuenta predeterminada en "+ Nuevo Movimiento"</label>
            <select id="u-cta-def" class="input">
              <option value="">Ninguna (primera disponible)</option>
              ${optsCuentas}
            </select>
          </div>

          <div class="form-field">
            <label for="u-cat-def">Categoría predeterminada en "+ Nuevo Movimiento"</label>
            <select id="u-cat-def" class="input">
              <option value="">Ninguna (primera disponible)</option>
              ${optsCats}
            </select>
          </div>

          <div class="switch-row">
            <div>
              <strong>Modo Privacidad (👁️)</strong>
              <div class="card-subtitle">Oculta todos los montos en pantalla ($ ••••••)</div>
            </div>
            <label class="switch">
              <input type="checkbox" id="u-privacidad" ${u.modo_privacidad ? "checked" : ""}>
              <span class="switch-slider"></span>
            </label>
          </div>

          <div class="switch-row">
            <div>
              <strong>Atajos rápidos de teclado</strong>
              <div class="card-subtitle">Navegá y cargá movimientos sin soltar el teclado</div>
            </div>
            <label class="switch">
              <input type="checkbox" id="u-atajos" ${u.atajos_teclado ? "checked" : ""}>
              <span class="switch-slider"></span>
            </label>
          </div>

          <div class="form-actions">
            <button type="submit" class="btn btn-primary">Guardar utilidades</button>
          </div>
        </form>
      </section>

      <div class="stack-list" style="gap:16px;">
        <section class="card">
          <div class="card-header">
            <h2 class="card-title">Atajos de Teclado</h2>
          </div>
          <div class="shortcuts-list">
            <div class="shortcut-item"><span>Nuevo movimiento</span><span class="kbd">N</span></div>
            <div class="shortcut-item"><span>Modo privacidad</span><span class="kbd">P</span></div>
            <div class="shortcut-item"><span>Ocultar/mostrar barra</span><span class="kbd">B</span></div>
            <div class="shortcut-item"><span>Ir a secciones</span><span class="kbd">1 - 6</span></div>
            <div class="shortcut-item"><span>Ayuda / Cerrar modal</span><span class="kbd">? / Esc</span></div>
          </div>
        </section>

        <section class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Respaldo de Datos de la Cuenta</h2>
              <span class="card-subtitle">Exportá o restaurá cuentas, categorías, movimientos y presupuestos (sin secretos de .env)</span>
            </div>
          </div>
          <div class="stack-list" style="gap:10px;margin-bottom:14px;">
            <label class="switch-row" style="cursor:pointer;">
              <div>
                <strong>Incluir preferencias visuales</strong>
                <div class="card-subtitle">Colores, tipografía, marca y utilidades de apariencia</div>
              </div>
              <span class="switch">
                <input type="checkbox" id="chk-respaldo-prefs" checked>
                <span class="switch-slider"></span>
              </span>
            </label>
            <label class="switch-row" style="cursor:pointer;">
              <div>
                <strong>Incluir configuración de IA</strong>
                <div class="card-subtitle">Proveedor, modelo y contexto financiero (nunca exporta tu API Key)</div>
              </div>
              <span class="switch">
                <input type="checkbox" id="chk-respaldo-ia" checked>
                <span class="switch-slider"></span>
              </span>
            </label>
          </div>
          <div class="onboarding-actions">
            <button type="button" class="btn btn-primary" id="btn-exportar-cuenta">⬇ Exportar datos de la cuenta (.json)</button>
            <label class="btn btn-secondary" style="cursor:pointer;">
              ⬆ Importar respaldo de cuenta (.json)
              <input type="file" id="inp-importar-cuenta" accept="application/json,.json" class="hidden">
            </label>
          </div>
        </section>

        <section class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Respaldo y Restauración de Diseño</h2>
              <span class="card-subtitle">Exportá o importá únicamente la apariencia visual en JSON</span>
            </div>
          </div>
          <div class="onboarding-actions">
            <button type="button" class="btn btn-secondary" id="btn-exportar-tema">⬇ Exportar tema (.json)</button>
            <label class="btn btn-secondary" style="cursor:pointer;">
              ⬆ Importar tema (.json)
              <input type="file" id="inp-importar-tema" accept="application/json,.json" class="hidden">
            </label>
            <button type="button" class="btn btn-danger" id="btn-reset-fabrica">↺ Restaurar diseño original</button>
          </div>
        </section>
      </div>
    </div>
  `;

  panel.querySelector("#form-utilidades").addEventListener("submit", async (e) => {
    e.preventDefault();
    const ctaVal = panel.querySelector("#u-cta-def").value;
    const catVal = panel.querySelector("#u-cat-def").value;
    try {
      await ctx.guardarPreferencias({
        utilidades: {
          moneda: panel.querySelector("#u-moneda").value,
          modo_privacidad: panel.querySelector("#u-privacidad").checked,
          atajos_teclado: panel.querySelector("#u-atajos").checked,
          cuenta_predeterminada_id: ctaVal ? Number(ctaVal) : null,
          categoria_predeterminada_id: catVal ? Number(catVal) : null,
        },
      });
      ctx.toast("Utilidades guardadas.", "success");
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });

  const descargarJson = (objeto, nombreArchivo) => {
    const json = JSON.stringify(objeto, null, 2);
    const blob = new Blob([json], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = nombreArchivo;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  panel.querySelector("#btn-exportar-cuenta").addEventListener("click", async () => {
    const incluirPrefs = Boolean(panel.querySelector("#chk-respaldo-prefs")?.checked);
    const incluirIa = Boolean(panel.querySelector("#chk-respaldo-ia")?.checked);
    try {
      const respaldo = await api.exportarRespaldo({
        incluir_preferencias_ui: incluirPrefs,
        incluir_configuracion_ia: incluirIa,
      });
      const fechaHoy = new Date().toISOString().slice(0, 10);
      descargarJson(respaldo, `economytracker_respaldo_${fechaHoy}.json`);
      ctx.toast("Respaldo de cuenta exportado correctamente.", "success");
    } catch (err) {
      ctx.toast(err.message || "No se pudo exportar el respaldo.", "error");
    }
  });

  panel.querySelector("#inp-importar-cuenta").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      if (file.size > 10 * 1024 * 1024) {
        ctx.toast("El archivo supera el límite permitido de 10 MB.", "error");
        return;
      }
      const text = await file.text();
      const parsed = JSON.parse(text);
      const resumen = await api.validarRespaldo(parsed);
      const c = resumen.conteo;

      ctx.openModal({
        title: "Confirmar restauración de respaldo",
        html: `
          <div class="stack-list" style="gap:12px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <span class="badge badge-ingreso">Checksum SHA-256 verificado</span>
              <span class="card-subtitle">Exportado: ${escapeHtml(formatearFechaHoraLocal(resumen.exportado_en))}</span>
            </div>

            <div class="list-item" style="flex-direction:column;align-items:stretch;gap:6px;">
              <div style="display:flex;justify-content:space-between;gap:8px;">
                <span>Patrimonio en respaldo</span>
                <strong class="monto">${escapeHtml(formatearMoneda(resumen.patrimonio_total_respaldo))}</strong>
              </div>
              <div class="card-subtitle">
                ${c.cuentas} cuentas · ${c.categorias} categorías · ${c.transacciones} transacciones · ${c.transferencias} transferencias · ${c.presupuestos} presupuestos · ${c.ahorros ?? 0} ahorros
              </div>
            </div>

            ${
              resumen.incluye_preferencias_ui
                ? `
              <label class="switch-row" style="cursor:pointer;">
                <div>
                  <strong>Aplicar preferencias visuales incluidas</strong>
                  <div class="card-subtitle">Reemplazará tus colores, fuente y marca actuales</div>
                </div>
                <span class="switch">
                  <input type="checkbox" id="chk-aplicar-prefs" checked>
                  <span class="switch-slider"></span>
                </span>
              </label>
            `
                : `<div class="card-subtitle">Este respaldo no incluye preferencias visuales.</div>`
            }

            ${
              resumen.incluye_configuracion_ia
                ? `
              <label class="switch-row" style="cursor:pointer;">
                <div>
                  <strong>Aplicar configuración y contexto de IA</strong>
                  <div class="card-subtitle">No modifica tu variable IA_API_KEY en .env</div>
                </div>
                <span class="switch">
                  <input type="checkbox" id="chk-aplicar-ia" checked>
                  <span class="switch-slider"></span>
                </span>
              </label>
            `
                : `<div class="card-subtitle">Este respaldo no incluye configuración de IA.</div>`
            }

            <div class="ia-response-card" style="border-color:var(--alerta);">
              <strong>Atención:</strong> Esta acción reemplazará los datos financieros actuales de tu cuenta. Antes de aplicar, se guardará un respaldo automático previo en <code>user_data/backups/</code>.
            </div>

            <div class="form-actions">
              <button type="button" class="btn btn-secondary" id="btn-cancelar-import-cuenta">Cancelar</button>
              <button type="button" class="btn btn-danger" id="btn-confirmar-import-cuenta">Restaurar cuenta</button>
            </div>
          </div>
        `,
        onMount: (bodyEl) => {
          bodyEl.querySelector("#btn-cancelar-import-cuenta").addEventListener("click", ctx.closeModal);
          const btnConfirmar = bodyEl.querySelector("#btn-confirmar-import-cuenta");
          btnConfirmar.addEventListener("click", async () => {
            btnConfirmar.disabled = true;
            btnConfirmar.textContent = "Restaurando...";
            try {
              const aplicarPrefs = Boolean(bodyEl.querySelector("#chk-aplicar-prefs")?.checked);
              const aplicarIa = Boolean(bodyEl.querySelector("#chk-aplicar-ia")?.checked);
              const res = await api.importarRespaldo({
                respaldo: parsed,
                aplicar_preferencias_ui: aplicarPrefs,
                aplicar_configuracion_ia: aplicarIa,
              });
              ctx.closeModal();
              await ctx.refreshAll();
              ctx.toast(
                `Cuenta restaurada (${res.conteo.cuentas} cuentas, ${res.conteo.transacciones} movimientos). Respaldo previo: ${res.respaldo_previo_archivo}.`,
                "success"
              );
            } catch (err) {
              btnConfirmar.disabled = false;
              btnConfirmar.textContent = "Restaurar cuenta";
              ctx.toast(err.message || "Error al restaurar el respaldo.", "error");
            }
          });
        },
      });
    } catch (err) {
      ctx.toast(err.message || "El archivo no es un respaldo válido.", "error");
    } finally {
      e.target.value = "";
    }
  });

  panel.querySelector("#btn-exportar-tema").addEventListener("click", () => {
    descargarJson(ctx.state.preferencias, "economytracker_tema.json");
    ctx.toast("Tema exportado en JSON.", "success");
  });

  panel.querySelector("#inp-importar-tema").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const nuevas = await api.reemplazarPreferencias(parsed);
      ctx.state.preferencias = nuevas;
      aplicarPreferenciasVisuales(nuevas);
      ctx.sincronizarControlesTopbar();
      ctx.toast("Tema importado y aplicado.", "success");
      renderTabUtilidades(panel, nuevas, ctx);
    } catch (err) {
      ctx.toast(err.message || "Archivo JSON de tema inválido.", "error");
    } finally {
      e.target.value = "";
    }
  });

  panel.querySelector("#btn-reset-fabrica").addEventListener("click", () => {
    ctx.openModal({
      title: "Restaurar diseño original",
      html: `
        <p>¿Confirmás restaurar los colores, tipografía, marca, fondo y utilidades de fábrica?</p>
        <p class="card-subtitle">No afecta tus cuentas, transacciones ni la configuración de IA.</p>
        <div class="form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-rst">Cancelar</button>
          <button type="button" class="btn btn-danger" id="btn-confirm-rst">Restaurar todo</button>
        </div>
      `,
      onMount: (bodyEl) => {
        bodyEl.querySelector("#btn-cancel-rst").addEventListener("click", ctx.closeModal);
        bodyEl.querySelector("#btn-confirm-rst").addEventListener("click", async () => {
          try {
            const def = await api.resetearPreferencias();
            ctx.state.preferencias = def;
            aplicarPreferenciasVisuales(def);
            ctx.sincronizarControlesTopbar();
            ctx.closeModal();
            ctx.toast("Diseño restaurado a valores de fábrica.", "success");
            const rootContainer = document.getElementById("view-container");
            if (rootContainer) renderAjustes(rootContainer, ctx);
          } catch (err) {
            ctx.toast(err.message, "error");
          }
        });
      },
    });
  });
}

const BADGE_ESTADO_ACTUALIZACION = {
  actualizado: { texto: "Al día", cls: "badge-ingreso" },
  actualizacion_disponible: { texto: "Actualización disponible", cls: "badge-alerta" },
  requiere_autenticacion: { texto: "Requiere autenticación", cls: "badge-egreso" },
  sin_conexion: { texto: "Sin conexión", cls: "badge-neutral" },
  rama_no_encontrada: { texto: "Rama no encontrada", cls: "badge-egreso" },
  entorno_no_git: { texto: "Modo solo aviso (sin Git)", cls: "badge-neutral" },
  desactivado: { texto: "Chequeo desactivado", cls: "badge-neutral" },
};

function parsearUrlGithubCliente(raw) {
  const txt = String(raw || "").trim();
  const match = txt.match(/^https?:\/\/(?:www\.)?github\.com\/([^/\s]+)\/([^/\s#?]+)(?:\/tree\/([^#?\s]+))?/i);
  if (!match) return null;
  const repo = `${match[1]}/${match[2].replace(/\.git$/i, "")}`;
  const rama = match[3] ? match[3].replace(/\/+$/, "") : null;
  return { repo, rama };
}

async function esperarReconexionServidor(ctx) {
  for (let intento = 0; intento < 30; intento++) {
    await new Promise((r) => setTimeout(r, 1200));
    try {
      await api.health();
      ctx.toast("Servidor actualizado y en línea. Recargando...", "success");
      window.location.reload();
      return;
    } catch {
      // Seguir esperando mientras el servidor reinicia
    }
  }
  ctx.toast("El servidor sigue reiniciando. Recargá la página en unos segundos.", "warn");
}

async function renderTabActualizaciones(panel, ctx, { forzar = false } = {}) {
  panel.innerHTML = `<div class="loading-box">Verificando estado de actualizaciones en GitHub...</div>`;

  let est;
  try {
    est = await ctx.verificarAvisoActualizacion({ forzar });
    if (!est) {
      est = await api.estadoActualizacion(forzar ? { forzar: true } : undefined);
      ctx.state.estadoActualizacion = est;
    }
  } catch (err) {
    panel.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message || "No se pudo consultar el estado de actualizaciones.")}</div>`;
    return;
  }

  const badge = BADGE_ESTADO_ACTUALIZACION[est.estado] || { texto: est.estado, cls: "badge-neutral" };
  const hayOmitido = Boolean(est.commit_omitido);
  const cambiosLocales = Boolean(est.cambios_locales_detectados);

  const commitsHtml =
    (est.historial_pendiente || []).length === 0
      ? ""
      : `
      <div class="stack-list" style="margin-top:10px;max-height:240px;overflow-y:auto;">
        ${est.historial_pendiente
          .map(
            (c) => `
          <div class="list-item">
            <div style="min-width:0;">
              <strong style="display:block;overflow-wrap:anywhere;">${escapeHtml(c.mensaje)}</strong>
              <div class="card-subtitle">
                <code>${escapeHtml(c.sha)}</code> · ${escapeHtml(c.autor)}
                ${c.fecha ? ` · ${escapeHtml(formatearFechaHoraLocal(c.fecha))}` : ""}
              </div>
            </div>
          </div>
        `
          )
          .join("")}
      </div>
    `;

  panel.innerHTML = `
    <div class="stack-list" style="gap:18px;">
      <!-- Tarjeta 1: Estado de versión -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Estado de Versión del Servidor</h2>
            <span class="card-subtitle">${escapeHtml(est.detalle)}</span>
          </div>
          <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="badge ${badge.cls}">${escapeHtml(badge.texto)}</span>
            <button type="button" class="btn btn-secondary btn-sm" id="btn-upd-buscar">🔄 Buscar actualizaciones ahora</button>
          </div>
        </div>

        <div class="grid-3">
          <div class="list-item" style="flex-direction:column;align-items:flex-start;gap:4px;">
            <span class="card-subtitle">Versión actual</span>
            <strong class="monto">v${escapeHtml(est.version_actual)}</strong>
            <span class="card-subtitle">${est.commit_local_corto ? `Commit <code>${escapeHtml(est.commit_local_corto)}</code>` : "Sin info Git local"}</span>
          </div>
          <div class="list-item" style="flex-direction:column;align-items:flex-start;gap:4px;">
            <span class="card-subtitle">Rama seguida</span>
            <strong><code>${escapeHtml(est.rama)}</code></strong>
            <span class="card-subtitle">${escapeHtml(est.repo)}</span>
          </div>
          <div class="list-item" style="flex-direction:column;align-items:flex-start;gap:4px;">
            <span class="card-subtitle">Última verificación</span>
            <strong>${est.ultima_verificacion ? escapeHtml(formatearFechaHoraLocal(est.ultima_verificacion)) : "Nunca"}</strong>
            <span class="card-subtitle">Remoto: ${est.version_remota ? `v${escapeHtml(est.version_remota)}` : (est.commit_remoto_corto ? `<code>${escapeHtml(est.commit_remoto_corto)}</code>` : "—")}</span>
          </div>
        </div>

        ${
          hayOmitido
            ? `
          <div class="list-item" style="margin-top:12px;">
            <span class="card-subtitle">Aviso omitido manualmente para el commit <code>${escapeHtml(est.commit_omitido.slice(0, 7))}</code>.</span>
            <button type="button" class="btn btn-ghost btn-sm" id="btn-upd-reactivar-aviso">Reactivar aviso</button>
          </div>
        `
            : ""
        }
      </section>

      <!-- Tarjeta 2: Novedades e instalación -->
      ${
        est.actualizacion_disponible
          ? `
        <section class="card" style="border-color:var(--accent);">
          <div class="card-header">
            <div>
              <h2 class="card-title">Novedades Disponibles (${est.commits_pendientes} ${est.commits_pendientes === 1 ? "commit" : "commits"})</h2>
              <span class="card-subtitle">
                La actualización es opcional. Antes de aplicarla se genera un respaldo automático en <code>user_data/backups/</code>, se avanza en modo <code>fast-forward</code> sin tocar <code>.env</code> ni <code>finanzas.db</code> y se ejecutan migraciones Alembic.
              </span>
            </div>
          </div>

          ${commitsHtml}

          ${
            cambiosLocales
              ? `
            <div class="warning-banner" style="margin-top:12px;">
              <div>
                <strong>⚠️ Archivos de código modificados localmente:</strong>
                ${est.archivos_locales_modificados.map((f) => `<code>${escapeHtml(f)}</code>`).join(", ")}
                <label style="display:flex;align-items:center;gap:8px;margin-top:8px;cursor:pointer;">
                  <input type="checkbox" id="chk-upd-stash">
                  <span>Guardar mis cambios locales en <code>git stash</code> antes de actualizar</span>
                </label>
              </div>
            </div>
          `
              : ""
          }

          ${
            est.commits_locales_adelantados > 0
              ? `
            <div class="warning-banner" style="margin-top:12px;">
              <div>
                Este servidor tiene <strong>${est.commits_locales_adelantados} commit(s) local(es)</strong> adelantado(s) respecto a GitHub. Resolvé la divergencia manualmente antes de actualizar automáticamente.
              </div>
            </div>
          `
              : ""
          }

          <div class="form-actions" style="margin-top:14px;">
            <button type="button" class="btn btn-secondary" id="btn-upd-omitir-tab">Omitir esta versión</button>
            ${
              est.es_repositorio_git
                ? `<button type="button" class="btn btn-primary" id="btn-upd-aplicar" ${est.puede_actualizar_automaticamente ? "" : "disabled"}>
                    ⬇ Actualizar servidor ahora
                  </button>`
                : `<a class="btn btn-primary" href="https://github.com/${encodeURI(est.repo)}/releases" target="_blank" rel="noopener">
                    ↗ Descargar nueva versión en GitHub Releases
                  </a>`
            }
          </div>
        </section>
      `
          : ""
      }

      <!-- Tarjeta 3: Configuración del canal GitHub -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Configuración del Canal GitHub</h2>
            <span class="card-subtitle">Compatible con repositorios privados (token o clave SSH) y servidores locales o en red</span>
          </div>
          <span class="badge ${est.token_github_configurado ? "badge-ingreso" : "badge-neutral"}">
            ${est.token_github_configurado ? "GITHUB_TOKEN configurado en .env" : "Sin GITHUB_TOKEN en .env"}
          </span>
        </div>

        <form id="form-upd-config" class="form-grid">
          <div class="form-field full">
            <label for="upd-repo">Repositorio o URL de GitHub</label>
            <input id="upd-repo" type="text" class="input" maxlength="250" value="${escapeHtml(est.repo)}" placeholder="santiquir/Economy-Tracker o URL completa" required>
          </div>

          <div class="form-field">
            <label for="upd-rama">Rama principal de actualizaciones</label>
            <input id="upd-rama" type="text" class="input" maxlength="120" value="${escapeHtml(est.rama)}" required>
            <div class="chips-row" style="margin-top:4px;">
              <button type="button" class="chip-btn" data-upd-rama="main">main</button>
              <button type="button" class="chip-btn" data-upd-rama="feat/antigravity-setup">feat/antigravity-setup</button>
            </div>
          </div>

          <div class="form-field">
            <label for="upd-intervalo">Frecuencia de verificación</label>
            <select id="upd-intervalo" class="input">
              ${[
                [15, "Cada 15 minutos"],
                [30, "Cada 30 minutos"],
                [60, "Cada 1 hora"],
                [360, "Cada 6 horas"],
                [1440, "Cada 24 horas"],
              ]
                .map(
                  ([val, lbl]) =>
                    `<option value="${val}" ${Number(est.intervalo_minutos) === val ? "selected" : ""}>${lbl}</option>`
                )
                .join("")}
            </select>
          </div>

          <label class="switch-row form-field full" style="cursor:pointer;">
            <div>
              <strong>Buscar actualizaciones automáticamente y mostrar aviso</strong>
              <div class="card-subtitle">Si lo desactivás, igual podés buscarlas manualmente con el botón de arriba</div>
            </div>
            <span class="switch">
              <input type="checkbox" id="upd-auto" ${est.chequeo_automatico ? "checked" : ""}>
              <span class="switch-slider"></span>
            </span>
          </label>

          <div class="form-field full">
            <div class="ia-response-card" style="font-size:12px;">
              <strong>Repositorio privado en servidor:</strong>
              agregá <code>GITHUB_TOKEN=tu_token_solo_lectura</code> (permiso <em>Contents: Read-only</em>) en el archivo <code>.env</code> del servidor y reiniciá, o configurá una <em>SSH Deploy Key</em> en el remoto <code>origin</code>. El token nunca se guarda en la base ni se expone en el navegador.
            </div>
          </div>

          <div class="form-field full form-actions">
            <button type="submit" class="btn btn-primary">Guardar configuración de actualizaciones</button>
          </div>
        </form>
      </section>
    </div>
  `;

  panel.querySelector("#btn-upd-buscar")?.addEventListener("click", () => {
    renderTabActualizaciones(panel, ctx, { forzar: true });
  });

  panel.querySelector("#btn-upd-reactivar-aviso")?.addEventListener("click", async () => {
    try {
      await api.actualizarConfiguracionActualizacion({ commit_omitido: null });
      ctx.toast("Avisos reactivados.", "success");
      await renderTabActualizaciones(panel, ctx, { forzar: false });
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });

  panel.querySelector("#btn-upd-omitir-tab")?.addEventListener("click", async () => {
    if (!est.commit_remoto) return;
    try {
      await api.actualizarConfiguracionActualizacion({ commit_omitido: est.commit_remoto });
      ctx.toast("Versión omitida. Te avisaremos cuando salga una nueva.", "info");
      await renderTabActualizaciones(panel, ctx, { forzar: false });
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });

  panel.querySelector("#btn-upd-aplicar")?.addEventListener("click", () => {
    const guardarStash = Boolean(panel.querySelector("#chk-upd-stash")?.checked);
    ctx.openModal({
      title: "Confirmar actualización del servidor",
      html: `
        <div class="stack-list" style="gap:12px;">
          <p style="margin:0;">
            Se aplicarán <strong>${est.commits_pendientes} cambio(s)</strong> desde <code>${escapeHtml(est.repo)}</code> (rama <code>${escapeHtml(est.rama)}</code>).
          </p>
          <div class="list-item" style="flex-direction:column;align-items:flex-start;gap:4px;">
            <span class="card-subtitle">• Se creará un respaldo automático previo en <code>user_data/backups/pre_update_*.json</code>.</span>
            <span class="card-subtitle">• No se modifican tus archivos <code>.env</code>, <code>finanzas.db</code> ni <code>user_data/</code>.</span>
            <span class="card-subtitle">• Se instalarán dependencias si cambió <code>requirements.txt</code> y se aplicarán migraciones Alembic.</span>
            ${guardarStash ? `<span class="card-subtitle text-alerta">• Tus cambios locales trackeados se guardarán en <code>git stash</code>.</span>` : ""}
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" id="btn-upd-cancel-modal">Cancelar</button>
            <button type="button" class="btn btn-primary" id="btn-upd-confirm-modal">Sí, actualizar ahora</button>
          </div>
        </div>
      `,
      onMount: (bodyEl) => {
        bodyEl.querySelector("#btn-upd-cancel-modal")?.addEventListener("click", ctx.closeModal);
        const btnOk = bodyEl.querySelector("#btn-upd-confirm-modal");
        btnOk?.addEventListener("click", async () => {
          btnOk.disabled = true;
          btnOk.textContent = "Actualizando servidor...";
          try {
            const resp = await api.aplicarActualizacion({
              guardar_cambios_locales_en_stash: guardarStash,
              instalar_dependencias: true,
              reiniciar_servidor: true,
            });
            ctx.closeModal();
            if (resp.reinicio_programado) {
              ctx.toast(`${resp.detalle} Reconectando...`, "success");
              await esperarReconexionServidor(ctx);
            } else {
              ctx.toast(resp.detalle, "success");
              await renderTabActualizaciones(panel, ctx, { forzar: true });
            }
          } catch (err) {
            btnOk.disabled = false;
            btnOk.textContent = "Sí, actualizar ahora";
            ctx.toast(err.message || "Error al aplicar la actualización.", "error");
          }
        });
      },
    });
  });

  const inpRepo = panel.querySelector("#upd-repo");
  const inpRama = panel.querySelector("#upd-rama");

  inpRepo?.addEventListener("change", () => {
    const parsed = parsearUrlGithubCliente(inpRepo.value);
    if (parsed) {
      inpRepo.value = parsed.repo;
      if (parsed.rama) {
        inpRama.value = parsed.rama;
        ctx.toast(`Detectado repo "${parsed.repo}" y rama "${parsed.rama}".`, "info");
      }
    }
  });

  panel.querySelectorAll("button[data-upd-rama]").forEach((btn) => {
    btn.addEventListener("click", () => {
      inpRama.value = btn.dataset.updRama || "main";
    });
  });

  panel.querySelector("#form-upd-config")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const parsed = parsearUrlGithubCliente(inpRepo.value);
    const repoFinal = parsed ? parsed.repo : inpRepo.value.trim();
    const ramaFinal = parsed && parsed.rama && inpRama.value.trim() === est.rama
      ? parsed.rama
      : inpRama.value.trim();

    try {
      await api.actualizarConfiguracionActualizacion({
        repo: repoFinal,
        rama: ramaFinal,
        chequeo_automatico: Boolean(panel.querySelector("#upd-auto")?.checked),
        intervalo_minutos: Number(panel.querySelector("#upd-intervalo")?.value || 30),
      });
      ctx.toast("Configuración de actualizaciones guardada.", "success");
      await renderTabActualizaciones(panel, ctx, { forzar: true });
    } catch (err) {
      ctx.toast(err.message || "No se pudo guardar la configuración.", "error");
    }
  });
}

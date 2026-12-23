// static/js/app.js
import { api } from "/static/js/api.js";
import {
  MONEDAS_CUENTA,
  REFERENCIAS_COTIZACION_USD,
  ahoraParaInputLocal,
  escapeHtml,
  etiquetaReferenciaCotizacion,
  formatearMoneda,
  formatearMontoCuenta,
  getMoneda,
  getPrivacidad,
  inputLocalAIsoUtc,
  mesActualUTC,
  setMoneda,
} from "/static/js/format.js";
import { aplicarPreferenciasVisuales } from "/static/js/theme.js";
import { ICONS } from "/static/js/icons.js";
import { renderAhorros } from "/static/js/views/ahorros.js";
import { renderAjustes } from "/static/js/views/ajustes.js";
import { renderCuentasCategorias } from "/static/js/views/cuentas_categorias.js";
import { renderDashboard } from "/static/js/views/dashboard.js";
import { renderIA } from "/static/js/views/ia.js";
import { renderMovimientos } from "/static/js/views/movimientos.js";
import { renderPresupuestos } from "/static/js/views/presupuestos.js";

const CATEGORIAS_SUGERIDAS = [
  "Supermercado",
  "Vivienda",
  "Transporte",
  "Servicios",
  "Salud",
  "Ocio",
  "Educación",
  "Sueldo",
  "Otros",
];

const TITULOS_VISTAS = {
  dashboard: "Dashboard",
  movimientos: "Movimientos",
  cuentas: "Cuentas y Categorías",
  presupuestos: "Presupuestos",
  ahorros: "Ahorros",
  ia: "Asistente IA",
  ajustes: "Ajustes",
};

const RENDERERS_VISTAS = {
  dashboard: renderDashboard,
  movimientos: renderMovimientos,
  cuentas: renderCuentasCategorias,
  presupuestos: renderPresupuestos,
  ahorros: renderAhorros,
  ia: renderIA,
  ajustes: renderAjustes,
};

const ATAJOS_VISTAS = [
  "dashboard",
  "movimientos",
  "cuentas",
  "presupuestos",
  "ahorros",
  "ia",
  "ajustes",
];

const state = {
  vistaActual: "dashboard",
  ajustesTab: "apariencia",
  mesSeleccionado: mesActualUTC(),
  cuentas: [],
  categorias: [],
  resumenAhorros: null,
  estadoIA: null,
  estadoActualizacion: null,
  historialIA: [],
  preferencias: null,
  pendienteAnalisisDesdeDashboard: false,
  pizarraEditando: false,
};

const dom = {
  viewContainer: document.getElementById("view-container"),
  viewTitle: document.getElementById("view-title"),
  globalMonth: document.getElementById("global-month"),
  globalCurrency: document.getElementById("global-currency"),
  sidebarCollapseBtn: document.getElementById("sidebar-collapse-btn"),
  privacyToggle: document.getElementById("privacy-toggle"),
  privacyIcon: document.getElementById("privacy-icon"),
  themeToggle: document.getElementById("theme-toggle"),
  themeIcon: document.getElementById("theme-icon"),
  settingsQuickBtn: document.getElementById("settings-quick-btn"),
  btnNuevoMovimiento: document.getElementById("btn-nuevo-movimiento"),
  modalBackdrop: document.getElementById("modal-backdrop"),
  modalTitle: document.getElementById("modal-title"),
  modalBody: document.getElementById("modal-body"),
  modalClose: document.getElementById("modal-close"),
  toastContainer: document.getElementById("toast-container"),
  healthDot: document.getElementById("health-dot"),
  healthText: document.getElementById("health-text"),
  sidebarIaDot: document.getElementById("sidebar-ia-dot"),
  sidebarUpdateDot: document.getElementById("sidebar-update-dot"),
  topbarUpdateDot: document.getElementById("topbar-update-dot"),
  updateNoticeBanner: document.getElementById("update-notice-banner"),
};

function toast(mensaje, tipo = "info") {
  const el = document.createElement("div");
  el.className = `toast toast-${tipo}`;
  el.textContent = mensaje;
  dom.toastContainer.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4500);
}

function openModal({ title, html, onMount }) {
  dom.modalTitle.textContent = title;
  dom.modalBody.innerHTML = html;
  dom.modalBackdrop.classList.remove("hidden");
  if (typeof onMount === "function") {
    onMount(dom.modalBody);
  }
}

function closeModal() {
  dom.modalBackdrop.classList.add("hidden");
  dom.modalBody.innerHTML = "";
}

function aplicarEstadoSidebar(colapsada) {
  document.body.classList.toggle("sidebar-collapsed", colapsada);
  const texto = colapsada ? "Expandir barra lateral (B)" : "Contraer barra lateral (B)";
  if (dom.sidebarCollapseBtn) {
    dom.sidebarCollapseBtn.setAttribute("aria-expanded", String(!colapsada));
    dom.sidebarCollapseBtn.setAttribute("aria-label", texto);
    dom.sidebarCollapseBtn.title = texto;
    const iconSpan = dom.sidebarCollapseBtn.querySelector("span");
    if (iconSpan) iconSpan.innerHTML = colapsada ? ICONS.chevronRight : ICONS.chevronLeft;
  }
}

function alternarSidebar() {
  const colapsada = !document.body.classList.contains("sidebar-collapsed");
  aplicarEstadoSidebar(colapsada);
  try {
    localStorage.setItem("et_sidebar_collapsed", colapsada ? "1" : "0");
  } catch {
    // Ignorar errores de almacenamiento (modo privado o cuota)
  }
}

function sincronizarControlesTopbar() {
  const modo = state.preferencias?.modo || document.documentElement.getAttribute("data-theme") || "dark";
  dom.themeIcon.innerHTML = modo === "dark" ? ICONS.sun : ICONS.moon;
  dom.globalCurrency.value = state.preferencias?.utilidades?.moneda || getMoneda();
  const priv = getPrivacidad();
  dom.privacyToggle.classList.toggle("btn-active-pill", priv);
  dom.privacyIcon.innerHTML = priv ? ICONS.eyeOff : ICONS.eye;
}

function actualizarIndicadorIA() {
  const dot = dom.sidebarIaDot;
  const navIa = document.querySelector('#sidebar-nav .nav-item[data-view="ia"]');
  const est = state.estadoIA;
  const iaDesactivada =
    !est ||
    est.activa === false ||
    est.habilitada_entorno === false ||
    est.estado === "desactivada" ||
    est.estado === "bloqueada_entorno";

  document.body.classList.toggle("ia-hidden", iaDesactivada);
  if (navIa) {
    navIa.classList.toggle("hidden", iaDesactivada);
  }

  if (!dot) return;
  dot.classList.remove("status-ok", "status-warn", "status-off");
  if (!est) {
    dot.classList.add("status-off");
    dot.title = "Estado IA desconocido";
    return;
  }
  if (est.disponible) {
    dot.classList.add("status-ok");
    dot.title = est.detalle;
  } else if (est.estado === "sin_configurar") {
    dot.classList.add("status-warn");
    dot.title = est.detalle;
  } else {
    dot.classList.add("status-off");
    dot.title = est.detalle;
  }
}

async function verificarHealth() {
  try {
    await api.health();
    dom.healthDot.className = "status-dot status-ok";
    dom.healthText.textContent = "API conectada";
  } catch {
    dom.healthDot.className = "status-dot status-warn";
    dom.healthText.textContent = "Sin conexión";
  }
}

function leerUpdatePospuesto() {
  try {
    return sessionStorage.getItem("et_update_pospuesto") || "";
  } catch {
    return "";
  }
}

function guardarUpdatePospuesto(sha) {
  try {
    if (sha) sessionStorage.setItem("et_update_pospuesto", sha);
    else sessionStorage.removeItem("et_update_pospuesto");
  } catch {
    // Ignorar en modo privado o sin cuota
  }
}

function renderBannerActualizacion() {
  const est = state.estadoActualizacion;
  const banner = dom.updateNoticeBanner;
  const hayDisp = Boolean(est && est.actualizacion_disponible);

  dom.sidebarUpdateDot?.classList.toggle("hidden", !hayDisp);
  dom.topbarUpdateDot?.classList.toggle("hidden", !hayDisp);

  if (!banner) return;
  if (!est || !est.aviso_activo || !est.commit_remoto) {
    banner.classList.add("hidden");
    banner.innerHTML = "";
    return;
  }

  if (leerUpdatePospuesto() === est.commit_remoto) {
    banner.classList.add("hidden");
    banner.innerHTML = "";
    return;
  }

  const verTxt = est.version_remota ? `v${est.version_remota}` : est.commit_remoto_corto || "nueva versión";
  const cantTxt = `${est.commits_pendientes} ${est.commits_pendientes === 1 ? "cambio nuevo" : "cambios nuevos"}`;
  banner.innerHTML = `
    <div class="update-banner-info">
      <div>
        <strong>Nueva actualización disponible (${escapeHtml(verTxt)})</strong>
        <span class="card-subtitle"> · ${escapeHtml(cantTxt)} en <code>${escapeHtml(est.rama)}</code> (opcional)</span>
      </div>
    </div>
    <div class="update-banner-actions">
      <button type="button" class="btn btn-primary btn-sm" id="btn-upd-ver">Ver novedades / Actualizar</button>
      <button type="button" class="btn btn-secondary btn-sm" id="btn-upd-tarde">Más tarde</button>
      <button type="button" class="btn btn-ghost btn-sm" id="btn-upd-omitir" title="No volver a avisar para esta versión">Omitir esta versión</button>
    </div>
  `;
  banner.classList.remove("hidden");

  banner.querySelector("#btn-upd-ver")?.addEventListener("click", () => {
    irAAjustes("actualizaciones");
  });

  banner.querySelector("#btn-upd-tarde")?.addEventListener("click", () => {
    guardarUpdatePospuesto(est.commit_remoto);
    banner.classList.add("hidden");
    toast("Recordatorio pospuesto para esta sesión.", "info");
  });

  banner.querySelector("#btn-upd-omitir")?.addEventListener("click", async () => {
    try {
      await api.actualizarConfiguracionActualizacion({ commit_omitido: est.commit_remoto });
      state.estadoActualizacion = {
        ...est,
        commit_omitido: est.commit_remoto,
        aviso_activo: false,
      };
      renderBannerActualizacion();
      toast("Versión omitida. Te avisaremos cuando salga una nueva.", "info");
    } catch (err) {
      toast(err.message || "No se pudo omitir la versión.", "error");
    }
  });
}

async function verificarAvisoActualizacion({ forzar = false } = {}) {
  try {
    const est = await api.estadoActualizacion(forzar ? { forzar: true } : undefined);
    state.estadoActualizacion = est;
    renderBannerActualizacion();
    return est;
  } catch {
    return null;
  }
}

async function recargarPreferencias() {
  const prefs = await api.obtenerPreferencias();
  state.preferencias = prefs;
  aplicarPreferenciasVisuales(prefs);
  sincronizarControlesTopbar();
  return prefs;
}

async function guardarPreferencias(parcial) {
  const nuevas = await api.actualizarPreferencias(parcial);
  state.preferencias = nuevas;
  aplicarPreferenciasVisuales(nuevas);
  sincronizarControlesTopbar();
  return nuevas;
}

async function refreshCatalogs() {
  const [cuentasRes, categoriasRes, estadoIaRes, prefsRes, ahorrosRes] = await Promise.allSettled([
    api.listarCuentas(),
    api.listarCategorias(),
    api.estadoIA(),
    api.obtenerPreferencias(),
    api.resumenAhorros({ mes_anio: state.mesSeleccionado }),
  ]);
  if (cuentasRes.status === "fulfilled") state.cuentas = cuentasRes.value || [];
  if (categoriasRes.status === "fulfilled") state.categorias = categoriasRes.value || [];
  if (estadoIaRes.status === "fulfilled") {
    state.estadoIA = estadoIaRes.value;
    actualizarIndicadorIA();
  }
  if (prefsRes.status === "fulfilled" && prefsRes.value) {
    state.preferencias = prefsRes.value;
    aplicarPreferenciasVisuales(prefsRes.value);
    sincronizarControlesTopbar();
  }
  if (ahorrosRes.status === "fulfilled") {
    state.resumenAhorros = ahorrosRes.value;
  }
}

let renderSeq = 0;

async function renderVistaActual() {
  const renderer = RENDERERS_VISTAS[state.vistaActual] || renderDashboard;
  dom.viewTitle.textContent = TITULOS_VISTAS[state.vistaActual] || "Dashboard";
  dom.viewContainer.dataset.renderId = String(++renderSeq);

  document.querySelectorAll("#sidebar-nav .nav-item").forEach((link) => {
    link.classList.toggle("active", link.dataset.view === state.vistaActual);
  });
  dom.settingsQuickBtn.classList.toggle("btn-active-pill", state.vistaActual === "ajustes");

  await renderer(dom.viewContainer, ctx);
}

async function refreshAll() {
  await refreshCatalogs();
  await renderVistaActual();
}

function navigate(vista) {
  const destino = RENDERERS_VISTAS[vista] ? vista : "dashboard";
  if (window.location.hash !== `#${destino}`) {
    window.location.hash = `#${destino}`;
  } else {
    state.vistaActual = destino;
    renderVistaActual();
  }
}

function irAAjustes(tab = "apariencia") {
  state.ajustesTab = tab;
  navigate("ajustes");
}

function abrirModalCuenta(cuentaEditar = null) {
  const esEdicion = Boolean(cuentaEditar);
  const monedaInicial = (cuentaEditar?.moneda || "ARS").toUpperCase();
  const refInicial = cuentaEditar?.referencia_cotizacion || (monedaInicial === "USD" ? "blue" : "oficial");
  const incluirInicial = cuentaEditar ? cuentaEditar.incluir_en_patrimonio !== false : true;
  const saldoInicial = cuentaEditar?.saldo_actual ?? "0.00";

  const optsMonedas = MONEDAS_CUENTA.map(
    (m) =>
      `<option value="${m.codigo}" ${m.codigo === monedaInicial ? "selected" : ""}>${escapeHtml(m.etiqueta)}</option>`
  ).join("");
  const optsRefsUsd = REFERENCIAS_COTIZACION_USD.map(
    (r) =>
      `<option value="${r.codigo}" ${r.codigo === refInicial ? "selected" : ""}>${escapeHtml(r.etiqueta)}</option>`
  ).join("");

  openModal({
    title: esEdicion ? `Editar Cuenta: ${cuentaEditar.nombre}` : "Nueva Cuenta",
    html: `
      <form id="form-cta-modal" class="form-grid">
        <div class="form-field full">
          <label for="nc-nombre">Nombre</label>
          <input id="nc-nombre" type="text" maxlength="100" class="input" placeholder="Ej. Mercado Pago, Steam, Caja USD" value="${escapeHtml(cuentaEditar?.nombre || "")}" required>
        </div>
        <div class="form-field">
          <label for="nc-tipo">Tipo</label>
          <input id="nc-tipo" type="text" maxlength="50" list="nc-tipos-list" class="input" placeholder="Billetera Virtual" value="${escapeHtml(cuentaEditar?.tipo || "")}" required>
          <datalist id="nc-tipos-list">
            <option value="Banco">
            <option value="Billetera Virtual">
            <option value="Efectivo">
            <option value="Inversión">
            <option value="Plataforma / Juegos">
          </datalist>
        </div>
        <div class="form-field">
          <label for="nc-moneda">Moneda</label>
          <select id="nc-moneda" class="input">${optsMonedas}</select>
        </div>
        <div class="form-field">
          <label for="nc-saldo" id="nc-saldo-label">${esEdicion ? "Saldo actual" : "Saldo inicial"} (${escapeHtml(monedaInicial)})</label>
          <input id="nc-saldo" type="number" step="0.01" min="0" class="input" value="${escapeHtml(saldoInicial)}" required>
        </div>
        <div class="form-field" id="nc-ref-wrap">
          <label for="nc-ref">Cotización de referencia a ARS</label>
          <select id="nc-ref" class="input">${optsRefsUsd}</select>
          <div id="nc-ref-fija" class="fx-preview-hint hidden">Usa cotización oficial de DolarApi.</div>
        </div>
        <div class="form-field full hidden" id="nc-fx-preview"></div>
        <div class="form-field full">
          <label class="switch-field-card" for="nc-incluir">
            <input id="nc-incluir" type="checkbox" ${incluirInicial ? "checked" : ""}>
            <span>
              <strong>Incluir en patrimonio y saldo total</strong>
              <span class="card-subtitle" style="display:block;margin-top:2px;">
                Desactivalo para saldos de uso exclusivo (ej. Steam, gift cards o puntos) para no sumarlos a tu dinero disponible, ahorros ni reportes mensuales.
              </span>
            </span>
          </label>
        </div>
        <div class="form-field full form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-nc">Cancelar</button>
          <button type="submit" class="btn btn-primary">${esEdicion ? "Guardar cambios" : "Crear cuenta"}</button>
        </div>
      </form>
    `,
    onMount: (bodyEl) => {
      const selMoneda = bodyEl.querySelector("#nc-moneda");
      const selRef = bodyEl.querySelector("#nc-ref");
      const refWrap = bodyEl.querySelector("#nc-ref-wrap");
      const refFija = bodyEl.querySelector("#nc-ref-fija");
      const inpSaldo = bodyEl.querySelector("#nc-saldo");
      const lblSaldo = bodyEl.querySelector("#nc-saldo-label");
      const previewEl = bodyEl.querySelector("#nc-fx-preview");
      let cacheCotizaciones = null;

      const actualizarPreview = async () => {
        const moneda = selMoneda.value;
        lblSaldo.textContent = `${esEdicion ? "Saldo actual" : "Saldo inicial"} (${moneda})`;
        const esArs = moneda === "ARS";
        const esUsd = moneda === "USD";
        refWrap.classList.toggle("hidden", esArs);
        selRef.classList.toggle("hidden", !esUsd);
        refFija.classList.toggle("hidden", esUsd || esArs);

        if (esArs) {
          previewEl.classList.add("hidden");
          previewEl.innerHTML = "";
          return;
        }

        previewEl.classList.remove("hidden");
        if (!cacheCotizaciones) {
          previewEl.innerHTML = `<span class="fx-preview-hint">Consultando referencia ARS…</span>`;
          try {
            cacheCotizaciones = await api.cotizacionesDivisas();
          } catch {
            cacheCotizaciones = { disponible: false, dolares: [], monedas: [] };
          }
        }
        if (!previewEl.isConnected) return;

        let tasa = null;
        let etiq = etiquetaReferenciaCotizacion(moneda, esUsd ? selRef.value : "oficial");
        if (cacheCotizaciones?.disponible) {
          if (esUsd) {
            const ref = selRef.value || "blue";
            const item =
              cacheCotizaciones.dolares?.find((d) => d.casa === ref || d.codigo === ref) ||
              cacheCotizaciones.dolares?.find((d) => d.casa === "blue") ||
              cacheCotizaciones.dolares?.find((d) => d.casa === "oficial");
            tasa = item ? (item.venta ?? item.compra) : null;
          } else {
            const item = cacheCotizaciones.monedas?.find((m) => String(m.moneda).toUpperCase() === moneda);
            tasa = item ? (item.venta ?? item.compra) : null;
          }
        }

        if (tasa !== null && Number(tasa) > 0) {
          const saldoNum = Number(inpSaldo.value || 0);
          const equiv = Number.isFinite(saldoNum) ? saldoNum * Number(tasa) : 0;
          const offlineTag = cacheCotizaciones.origen === "cache_offline" ? " · caché offline" : "";
          previewEl.innerHTML = `
            <span class="fx-preview-hint">
              Referencia actual: <strong>1 ${escapeHtml(moneda)} = ${escapeHtml(formatearMontoCuenta(tasa, "ARS"))}</strong> (${escapeHtml(etiq)}${offlineTag})
              · Equivalente: <strong>≈ ${escapeHtml(formatearMontoCuenta(equiv, "ARS"))}</strong>
            </span>
          `;
        } else {
          previewEl.innerHTML = `
            <span class="fx-preview-hint">
              Sin cotización ARS disponible ahora (podés guardar la cuenta igual y convertirla cuando haya conexión).
            </span>
          `;
        }
      };

      selMoneda.addEventListener("change", actualizarPreview);
      selRef.addEventListener("change", actualizarPreview);
      inpSaldo.addEventListener("input", actualizarPreview);
      actualizarPreview();

      bodyEl.querySelector("#btn-cancel-nc").addEventListener("click", closeModal);
      bodyEl.querySelector("#form-cta-modal").addEventListener("submit", async (e) => {
        e.preventDefault();
        const moneda = selMoneda.value;
        const payload = {
          nombre: bodyEl.querySelector("#nc-nombre").value.trim(),
          tipo: bodyEl.querySelector("#nc-tipo").value.trim(),
          moneda,
          referencia_cotizacion: moneda === "USD" ? selRef.value : moneda === "ARS" ? null : "oficial",
          incluir_en_patrimonio: bodyEl.querySelector("#nc-incluir").checked,
          saldo_actual: inpSaldo.value || "0.00",
        };
        try {
          if (esEdicion) {
            await api.actualizarCuenta(cuentaEditar.id, payload);
            toast("Cuenta actualizada correctamente.", "success");
          } else {
            await api.crearCuenta(payload);
            toast("Cuenta creada correctamente.", "success");
          }
          closeModal();
          await refreshAll();
        } catch (err) {
          toast(err.message, "error");
        }
      });
    },
  });
}

function abrirModalNuevaCuenta() {
  abrirModalCuenta(null);
}

function abrirModalEditarCuenta(cuenta) {
  abrirModalCuenta(cuenta);
}

async function cargarCategoriasSugeridas() {
  const existentes = new Set(state.categorias.map((c) => c.nombre.toLowerCase()));
  const faltantes = CATEGORIAS_SUGERIDAS.filter((n) => !existentes.has(n.toLowerCase()));
  if (faltantes.length === 0) {
    toast("Las categorías sugeridas ya están cargadas.", "info");
    return;
  }
  let creadas = 0;
  for (const nombre of faltantes) {
    try {
      await api.crearCategoria({ nombre });
      creadas++;
    } catch {
      // Ignorar si ya existía por alguna condición concurrente
    }
  }
  toast(`Se agregaron ${creadas} categorías sugeridas.`, "success");
  await refreshAll();
}

function openNuevoMovimiento(tipoInicial = "EGRESO") {
  if (state.cuentas.length === 0) {
    toast("Primero creá al menos una cuenta.", "warn");
    abrirModalNuevaCuenta();
    return;
  }

  let tipoActual = tipoInicial;
  const ctaDefId = state.preferencias?.utilidades?.cuenta_predeterminada_id;
  const catDefId = state.preferencias?.utilidades?.categoria_predeterminada_id;

  const opcCuentas = state.cuentas
    .map((c) => {
      const tagExc = c.incluir_en_patrimonio === false ? " · Excluida" : "";
      return `<option value="${c.id}" ${c.id === ctaDefId ? "selected" : ""}>${escapeHtml(c.nombre)} (${escapeHtml(formatearMontoCuenta(c.saldo_actual, c.moneda || "ARS"))}${tagExc})</option>`;
    })
    .join("");
  const opcCats = state.categorias
    .map(
      (c) =>
        `<option value="${c.id}" ${c.id === catDefId ? "selected" : ""}>${escapeHtml(c.nombre)}</option>`
    )
    .join("");

  openModal({
    title: "Nuevo Movimiento",
    html: `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="segmented" id="nm-kind">
          <button type="button" data-kind="EGRESO" class="${tipoActual === "EGRESO" ? "active" : ""}">Egreso</button>
          <button type="button" data-kind="INGRESO" class="${tipoActual === "INGRESO" ? "active" : ""}">Ingreso</button>
          <button type="button" data-kind="TRANSFERENCIA" class="${tipoActual === "TRANSFERENCIA" ? "active" : ""}">Transferencia</button>
        </div>

        <form id="form-nm" class="form-grid">
          <div class="form-field">
            <label for="nm-monto" id="nm-monto-label">Monto</label>
            <input id="nm-monto" type="number" step="0.01" min="0.01" class="input" placeholder="1500.00" required>
          </div>
          <div class="form-field">
            <label for="nm-fecha">Fecha y hora (local)</label>
            <input id="nm-fecha" type="datetime-local" class="input" value="${escapeHtml(ahoraParaInputLocal())}" required>
          </div>
          <div class="form-field full">
            <label for="nm-motivo">Motivo / Descripción</label>
            <input id="nm-motivo" type="text" maxlength="255" class="input" placeholder="Ej. Compra semanal" required>
          </div>

          <div id="nm-tx-fields" class="form-field full" style="display:contents;">
            <div class="form-field">
              <label for="nm-cuenta">Cuenta</label>
              <select id="nm-cuenta" class="input">${opcCuentas}</select>
            </div>
            <div class="form-field">
              <label for="nm-cat">Categoría</label>
              <select id="nm-cat" class="input">${opcCats || '<option value="">Sin categorías</option>'}</select>
            </div>
          </div>

          <div id="nm-tr-fields" class="form-field full hidden" style="display:contents;">
            <div class="form-field">
              <label for="nm-origen">Cuenta origen</label>
              <select id="nm-origen" class="input">${opcCuentas}</select>
            </div>
            <div class="form-field">
              <label for="nm-destino">Cuenta destino</label>
              <select id="nm-destino" class="input">${opcCuentas}</select>
            </div>
          </div>

          <div id="nm-ahorro-alert" class="form-field full hidden"></div>

          <div class="form-field full form-actions">
            <button type="button" class="btn btn-secondary" id="btn-cancel-nm">Cancelar</button>
            <button type="submit" class="btn btn-primary">Guardar movimiento</button>
          </div>
        </form>
      </div>
    `,
    onMount: (bodyEl) => {
      const txFields = bodyEl.querySelector("#nm-tx-fields");
      const trFields = bodyEl.querySelector("#nm-tr-fields");
      const selCuenta = bodyEl.querySelector("#nm-cuenta");
      const selOrigen = bodyEl.querySelector("#nm-origen");
      const selDestino = bodyEl.querySelector("#nm-destino");
      const inpMonto = bodyEl.querySelector("#nm-monto");
      const lblMonto = bodyEl.querySelector("#nm-monto-label");
      const alertAhorroEl = bodyEl.querySelector("#nm-ahorro-alert");
      if (state.cuentas.length > 1 && selDestino && selOrigen) {
        const idxDistinto = state.cuentas.findIndex((c) => c.id !== Number(selOrigen.value));
        selDestino.selectedIndex = idxDistinto >= 0 ? idxDistinto : 1;
      }

      const obtenerCuentaPorId = (id) => state.cuentas.find((c) => c.id === Number(id)) || null;

      const actualizarAlertaAhorros = () => {
        if (!alertAhorroEl) return;
        if (tipoActual === "TRANSFERENCIA") {
          const orig = obtenerCuentaPorId(selOrigen?.value);
          const dest = obtenerCuentaPorId(selDestino?.value);
          if (orig && dest && (orig.moneda || "ARS") !== (dest.moneda || "ARS")) {
            alertAhorroEl.classList.remove("hidden");
            alertAhorroEl.innerHTML = `
              <div class="warning-banner">
                <div>
                  <strong>Monedas distintas (${escapeHtml(orig.moneda)} → ${escapeHtml(dest.moneda)}):</strong>
                  las transferencias directas requieren cuentas en la misma moneda.
                </div>
              </div>
            `;
            return;
          }
          alertAhorroEl.classList.add("hidden");
          alertAhorroEl.innerHTML = "";
          return;
        }

        const ctaSel = obtenerCuentaPorId(selCuenta?.value);
        if (ctaSel && ctaSel.incluir_en_patrimonio === false) {
          alertAhorroEl.classList.add("hidden");
          alertAhorroEl.innerHTML = "";
          return;
        }

        const resAh = state.resumenAhorros;
        const totalAh = Number(resAh?.total_ahorrado || 0);
        const libre = Number(resAh?.saldo_libre_disponible || 0);
        const montoRaw = Number(inpMonto?.value || 0);
        let montoEnArs = montoRaw;
        if (ctaSel && (ctaSel.moneda || "ARS") !== "ARS") {
          const tasa = Number(ctaSel.tasa_ars || 0);
          if (!(tasa > 0)) {
            alertAhorroEl.classList.add("hidden");
            alertAhorroEl.innerHTML = "";
            return;
          }
          montoEnArs = montoRaw * tasa;
        }

        if (tipoActual !== "EGRESO" || totalAh <= 0) {
          alertAhorroEl.classList.add("hidden");
          alertAhorroEl.innerHTML = "";
          return;
        }

        if (libre <= 0) {
          alertAhorroEl.classList.remove("hidden");
          alertAhorroEl.innerHTML = `
            <div class="warning-banner">
              <div>
                <strong>Saldo libre en ${escapeHtml(formatearMoneda(0))}:</strong>
                todo tu dinero actual (${escapeHtml(formatearMoneda(totalAh))}) está reservado en tus ahorros. Si registrás este gasto, se descontará de tus ahorros.
              </div>
            </div>
          `;
        } else if (montoEnArs > libre) {
          const dif = montoEnArs - libre;
          alertAhorroEl.classList.remove("hidden");
          alertAhorroEl.innerHTML = `
            <div class="warning-banner">
              <div>
                <strong>Se utilizarán tus ahorros:</strong>
                tu saldo libre es <strong>${escapeHtml(formatearMoneda(libre))}</strong>. Este gasto usará <strong>${escapeHtml(formatearMoneda(dif))}</strong> de tus ahorros.
              </div>
            </div>
          `;
        } else {
          alertAhorroEl.classList.add("hidden");
          alertAhorroEl.innerHTML = "";
        }
      };

      const actualizarLabelMonto = () => {
        if (!lblMonto) return;
        const cta =
          tipoActual === "TRANSFERENCIA"
            ? obtenerCuentaPorId(selOrigen?.value)
            : obtenerCuentaPorId(selCuenta?.value);
        lblMonto.textContent = cta ? `Monto (${cta.moneda || "ARS"})` : "Monto";
      };

      const actualizarCampos = () => {
        const esTr = tipoActual === "TRANSFERENCIA";
        txFields.classList.toggle("hidden", esTr);
        trFields.classList.toggle("hidden", !esTr);
        actualizarLabelMonto();
        actualizarAlertaAhorros();
      };
      actualizarCampos();
      inpMonto?.addEventListener("input", actualizarAlertaAhorros);
      selCuenta?.addEventListener("change", () => {
        actualizarLabelMonto();
        actualizarAlertaAhorros();
      });
      selOrigen?.addEventListener("change", () => {
        actualizarLabelMonto();
        actualizarAlertaAhorros();
      });
      selDestino?.addEventListener("change", actualizarAlertaAhorros);

      bodyEl.querySelectorAll("#nm-kind button").forEach((btn) => {
        btn.addEventListener("click", () => {
          tipoActual = btn.dataset.kind;
          bodyEl.querySelectorAll("#nm-kind button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          actualizarCampos();
        });
      });

      bodyEl.querySelector("#btn-cancel-nm").addEventListener("click", closeModal);
      bodyEl.querySelector("#form-nm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const monto = bodyEl.querySelector("#nm-monto").value;
        const motivo = bodyEl.querySelector("#nm-motivo").value.trim();
        const fecha = inputLocalAIsoUtc(bodyEl.querySelector("#nm-fecha").value);

        try {
          if (tipoActual === "TRANSFERENCIA") {
            if (state.cuentas.length < 2) {
              toast("Necesitás al menos 2 cuentas para hacer una transferencia.", "warn");
              return;
            }
            const origen = Number(selOrigen.value);
            const destino = Number(selDestino.value);
            await api.crearTransferencia({
              monto,
              motivo,
              fecha,
              cuenta_origen_id: origen,
              cuenta_destino_id: destino,
            });
            closeModal();
            toast("Transferencia registrada.", "success");
            await refreshAll();
          } else {
            if (state.categorias.length === 0) {
              toast("Primero creá o cargá categorías para registrar transacciones.", "warn");
              return;
            }
            const baseTx = {
              monto,
              motivo,
              fecha,
              tipo: tipoActual,
              cuenta_id: Number(bodyEl.querySelector("#nm-cuenta").value),
              categoria_id: Number(bodyEl.querySelector("#nm-cat").value),
            };
            const res = await ejecutarConConfirmacionAhorros(({ confirmar_uso_ahorros, ahorro_origen_id }) =>
              api.crearTransaccion({
                ...baseTx,
                confirmar_uso_ahorros,
                ahorro_origen_id,
              })
            );
            if (!res.confirmado) return;
            closeModal();
            toast(
              res.usoAhorros
                ? `${tipoActual === "INGRESO" ? "Ingreso" : "Egreso"} registrado (descontado de ahorros).`
                : `${tipoActual === "INGRESO" ? "Ingreso" : "Egreso"} registrado.`,
              res.usoAhorros ? "warn" : "success"
            );
            await refreshAll();
          }
        } catch (err) {
          toast(err.message, "error");
        }
      });
    },
  });
}

async function ejecutarConConfirmacionAhorros(operacionFn) {
  try {
    const resultado = await operacionFn({
      confirmar_uso_ahorros: false,
      ahorro_origen_id: null,
    });
    return { confirmado: true, usoAhorros: false, resultado };
  } catch (err) {
    const det = err?.data?.detail;
    if (err?.status !== 409 || !det || det.codigo !== "ADVERTENCIA_USO_AHORROS") {
      throw err;
    }

    const disponibles = Array.isArray(det.ahorros_disponibles) ? det.ahorros_disponibles : [];
    return new Promise((resolve, reject) => {
      const opcionesHtml = disponibles
        .map(
          (a) =>
            `<option value="${a.id}">${a.icono ? `${escapeHtml(a.icono)} ` : ""}${escapeHtml(a.nombre)} (${escapeHtml(formatearMoneda(a.monto_actual))})</option>`
        )
        .join("");

      openModal({
        title: "Confirmar uso de ahorros",
        html: `
          <div class="stack-list" style="gap:12px;">
            <div class="warning-banner">
              <div>
                <strong>Saldo libre insuficiente.</strong> Lo único que te queda de respaldo está guardado en tus ahorros.
              </div>
            </div>
            <div class="list-item" style="flex-direction:column;align-items:stretch;gap:6px;">
              <div style="display:flex;justify-content:space-between;gap:8px;">
                <span>Total reservado en ahorros</span>
                <strong class="monto">${escapeHtml(formatearMoneda(det.total_ahorrado))}</strong>
              </div>
              <div style="display:flex;justify-content:space-between;gap:8px;">
                <span>Patrimonio luego del gasto</span>
                <strong class="monto">${escapeHtml(formatearMoneda(det.patrimonio_resultante))}</strong>
              </div>
              <div style="display:flex;justify-content:space-between;gap:8px;">
                <span>Monto que se tomará de ahorros</span>
                <strong class="monto text-egreso">-${escapeHtml(formatearMoneda(det.monto_faltante_ahorros))}</strong>
              </div>
            </div>
            ${
              disponibles.length > 0
                ? `
              <div class="form-field">
                <label for="ahorro-warn-origen">¿De qué ahorro querés tomarlo primero?</label>
                <select id="ahorro-warn-origen" class="input">
                  <option value="">Automático (priorizar ahorros sin meta fija)</option>
                  ${opcionesHtml}
                </select>
              </div>
            `
                : ""
            }
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" id="btn-warn-ahorro-cancel">Cancelar operación</button>
              <button type="button" class="btn btn-danger" id="btn-warn-ahorro-ok">Sí, usar mis ahorros</button>
            </div>
          </div>
        `,
        onMount: (bodyEl) => {
          bodyEl.querySelector("#btn-warn-ahorro-cancel")?.addEventListener("click", () => {
            closeModal();
            resolve({ confirmado: false, usoAhorros: false, resultado: null });
          });
          const btnOk = bodyEl.querySelector("#btn-warn-ahorro-ok");
          btnOk?.addEventListener("click", async () => {
            btnOk.disabled = true;
            btnOk.textContent = "Aplicando...";
            const selVal = bodyEl.querySelector("#ahorro-warn-origen")?.value;
            const origenId = selVal ? Number(selVal) : null;
            try {
              const resultado = await operacionFn({
                confirmar_uso_ahorros: true,
                ahorro_origen_id: origenId,
              });
              resolve({ confirmado: true, usoAhorros: true, resultado });
            } catch (err2) {
              closeModal();
              reject(err2);
            }
          });
        },
      });
    });
  }
}

function analizarMesDesdeDashboard() {
  state.pendienteAnalisisDesdeDashboard = true;
  navigate("ia");
}

function abrirAyudaAtajos() {
  openModal({
    title: "Atajos Rápidos de Teclado",
    html: `
      <div class="shortcuts-list">
        <div class="shortcut-item"><span>Nuevo movimiento</span><span class="kbd">N</span></div>
        <div class="shortcut-item"><span>Modo privacidad</span><span class="kbd">P</span></div>
        <div class="shortcut-item"><span>Ocultar/mostrar barra</span><span class="kbd">B</span></div>
        <div class="shortcut-item"><span>Dashboard</span><span class="kbd">1</span></div>
        <div class="shortcut-item"><span>Movimientos</span><span class="kbd">2</span></div>
        <div class="shortcut-item"><span>Cuentas y Categorías</span><span class="kbd">3</span></div>
        <div class="shortcut-item"><span>Presupuestos</span><span class="kbd">4</span></div>
        <div class="shortcut-item"><span>Ahorros</span><span class="kbd">5</span></div>
        <div class="shortcut-item"><span>Asistente IA</span><span class="kbd">6</span></div>
        <div class="shortcut-item"><span>Ajustes</span><span class="kbd">7</span></div>
      </div>
      <div class="form-actions" style="margin-top:16px;">
        <button type="button" class="btn btn-primary" id="btn-cerrar-atajos">Entendido</button>
      </div>
    `,
    onMount: (bodyEl) => {
      bodyEl.querySelector("#btn-cerrar-atajos").addEventListener("click", closeModal);
    },
  });
}

async function alternarPrivacidad() {
  const nuevo = !getPrivacidad();
  try {
    await guardarPreferencias({ utilidades: { modo_privacidad: nuevo } });
    await renderVistaActual();
  } catch (err) {
    toast(err.message, "error");
  }
}

const ctx = {
  state,
  navigate,
  irAAjustes,
  refreshAll,
  refreshCatalogs,
  openModal,
  closeModal,
  toast,
  openNuevoMovimiento,
  CATEGORIAS_SUGERIDAS,
  cargarCategoriasSugeridas,
  abrirModalNuevaCuenta,
  abrirModalEditarCuenta,
  analizarMesDesdeDashboard,
  actualizarIndicadorIA,
  guardarPreferencias,
  recargarPreferencias,
  sincronizarControlesTopbar,
  ejecutarConConfirmacionAhorros,
  verificarAvisoActualizacion,
  renderBannerActualizacion,
};

function resolverVistaDesdeHash() {
  const hash = (window.location.hash || "#dashboard").replace(/^#/, "");
  return RENDERERS_VISTAS[hash] ? hash : "dashboard";
}

async function init() {
  let sidebarColapsada = false;
  try {
    sidebarColapsada = localStorage.getItem("et_sidebar_collapsed") === "1";
  } catch {
    sidebarColapsada = false;
  }
  aplicarEstadoSidebar(sidebarColapsada);

  dom.sidebarCollapseBtn?.addEventListener("click", alternarSidebar);

  dom.globalMonth.value = state.mesSeleccionado;

  dom.privacyToggle.addEventListener("click", alternarPrivacidad);

  dom.themeToggle.addEventListener("click", async () => {
    const actual = state.preferencias?.modo || document.documentElement.getAttribute("data-theme") || "dark";
    const siguiente = actual === "dark" ? "light" : "dark";
    try {
      await guardarPreferencias({ modo: siguiente });
      if (state.vistaActual === "ajustes") {
        await renderVistaActual();
      }
    } catch (err) {
      toast(err.message, "error");
    }
  });

  dom.settingsQuickBtn.addEventListener("click", () => navigate("ajustes"));

  dom.globalCurrency.addEventListener("change", async () => {
    const moneda = dom.globalCurrency.value;
    setMoneda(moneda);
    try {
      await guardarPreferencias({ utilidades: { moneda } });
    } catch (err) {
      toast(err.message, "error");
    }
    await renderVistaActual();
  });

  dom.globalMonth.addEventListener("change", () => {
    if (dom.globalMonth.value) {
      state.mesSeleccionado = dom.globalMonth.value;
      renderVistaActual();
    }
  });

  dom.btnNuevoMovimiento.addEventListener("click", () => openNuevoMovimiento("EGRESO"));
  dom.modalClose.addEventListener("click", closeModal);
  dom.modalBackdrop.addEventListener("click", (e) => {
    if (e.target === dom.modalBackdrop) closeModal();
  });

  document.addEventListener("keydown", (e) => {
    if (!dom.modalBackdrop.classList.contains("hidden")) {
      if (e.key === "Escape") closeModal();
      return;
    }

    if (state.preferencias?.utilidades?.atajos_teclado === false) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = document.activeElement?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || document.activeElement?.isContentEditable) {
      return;
    }

    if (e.key === "n" || e.key === "N") {
      e.preventDefault();
      openNuevoMovimiento("EGRESO");
    } else if (e.key === "p" || e.key === "P") {
      e.preventDefault();
      alternarPrivacidad();
    } else if (e.key === "b" || e.key === "B") {
      e.preventDefault();
      alternarSidebar();
    } else if (e.key === "?") {
      e.preventDefault();
      abrirAyudaAtajos();
    } else if (/^[1-7]$/.test(e.key)) {
      const destino = ATAJOS_VISTAS[Number(e.key) - 1];
      if (destino === "ia" && document.body.classList.contains("ia-hidden")) return;
      e.preventDefault();
      navigate(destino);
    }
  });

  window.addEventListener("hashchange", () => {
    state.vistaActual = resolverVistaDesdeHash();
    renderVistaActual();
  });

  state.vistaActual = resolverVistaDesdeHash();
  await Promise.all([verificarHealth(), refreshCatalogs()]);
  await renderVistaActual();
  verificarAvisoActualizacion();
  iniciarSesionEscritorio();
}

async function iniciarSesionEscritorio() {
  if (typeof EventSource === "undefined") return;
  try {
    const info = await api.estadoEscritorio();
    if (!info?.modo_escritorio || !info?.auto_apagado) return;
    const cid =
      (window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`);
    const es = new EventSource(`/sistema/escritorio/sesion?cid=${encodeURIComponent(cid)}`);
    let cerrado = false;
    const cerrar = () => {
      if (cerrado) return;
      cerrado = true;
      try {
        es.close();
      } catch {
        // Ignorar errores al cerrar EventSource
      }
      try {
        navigator.sendBeacon?.(`/sistema/escritorio/cerrar?cid=${encodeURIComponent(cid)}`);
      } catch {
        // Ignorar errores de sendBeacon
      }
    };
    window.addEventListener("pagehide", cerrar, { once: true });
    window.addEventListener("beforeunload", cerrar, { once: true });
  } catch {
    // En modo servidor web estándar el endpoint no afecta el flujo normal
  }
}

init();

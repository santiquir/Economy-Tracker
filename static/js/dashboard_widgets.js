// static/js/dashboard_widgets.js
import { api } from "/static/js/api.js";
import { colorPorIndice, renderGraficoDona, renderGraficoEvolucion } from "/static/js/charts.js";
import { ICONS } from "/static/js/icons.js";
import {
  escapeHtml,
  etiquetaReferenciaCotizacion,
  formatearFechaHoraLocal,
  formatearMesLegible,
  formatearMoneda,
  formatearMonedaCodigo,
  formatearMonedaCorta,
  formatearMontoCuenta,
  formatearPorcentaje,
} from "/static/js/format.js";
import { abrirModalMovimientoAhorro } from "/static/js/views/ahorros.js";

export const TAMANOS_WIDGET = {
  sm: { etiqueta: "1/4", nombre: "Compacto (1/4)" },
  md: { etiqueta: "1/3", nombre: "Mediano (1/3)" },
  lg: { etiqueta: "1/2", nombre: "Medio ancho (1/2)" },
  xl: { etiqueta: "2/3", nombre: "Grande (2/3)" },
  full: { etiqueta: "100%", nombre: "Ancho completo (100%)" },
};

export const CATEGORIAS_WIDGETS = {
  metricas: "Métricas KPI",
  graficos: "Gráficos y Análisis",
  seguimiento: "Seguimiento y Listas",
  utilidades: "Utilidades",
  mercados: "Mercados y Divisas (DolarApi)",
};

const DIVISAS_CACHE_STORAGE_KEY = "et_divisas_cache_v1";
const OPCIONES_DIVISA_DEFECTO = [
  { codigo: "blue", nombre: "Dólar Blue" },
  { codigo: "oficial", nombre: "Dólar Oficial" },
  { codigo: "bolsa", nombre: "Dólar MEP (Bolsa)" },
  { codigo: "contadoconliqui", nombre: "Dólar CCL" },
  { codigo: "cripto", nombre: "Dólar Cripto" },
  { codigo: "tarjeta", nombre: "Dólar Tarjeta" },
  { codigo: "mayorista", nombre: "Dólar Mayorista" },
  { codigo: "eur", nombre: "Euro (EUR)" },
  { codigo: "brl", nombre: "Real Brasileño (BRL)" },
  { codigo: "clp", nombre: "Peso Chileno (CLP)" },
  { codigo: "uyu", nombre: "Peso Uruguayo (UYU)" },
];

let cacheDivisasMem = { data: null, ts: 0 };
const promesasDivisasEnVuelo = new Map();

function leerCacheDivisasLocal() {
  try {
    const raw = localStorage.getItem(DIVISAS_CACHE_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.dolares)) return null;
    return parsed;
  } catch {
    return null;
  }
}

function guardarCacheDivisasLocal(data) {
  try {
    localStorage.setItem(DIVISAS_CACHE_STORAGE_KEY, JSON.stringify(data));
  } catch {
    // Ignorar errores de cuota o modo privado
  }
}

export async function obtenerCotizacionesCompartidas({ forzar = false } = {}) {
  const ahora = Date.now();
  if (!forzar && cacheDivisasMem.data && ahora - cacheDivisasMem.ts < 30_000) {
    return cacheDivisasMem.data;
  }

  const claveVuelo = forzar ? "forzar" : "normal";
  if (promesasDivisasEnVuelo.has(claveVuelo)) {
    return promesasDivisasEnVuelo.get(claveVuelo);
  }

  const tarea = (async () => {
    try {
      const res = await api.cotizacionesDivisas(forzar ? { forzar: true } : undefined);
      if (res && res.disponible) {
        guardarCacheDivisasLocal(res);
        cacheDivisasMem = { data: res, ts: Date.now() };
        return res;
      }
      const local = leerCacheDivisasLocal();
      if (local && (local.dolares?.length || local.monedas?.length)) {
        const offline = {
          ...local,
          disponible: true,
          en_linea: false,
          desactualizado: true,
          origen: "cache_offline",
          detalle_estado: "Sin conexión con DolarApi. Mostrando última cotización guardada.",
        };
        cacheDivisasMem = { data: offline, ts: Date.now() };
        return offline;
      }
      const vacio = res || {
        disponible: false,
        en_linea: false,
        desactualizado: false,
        origen: "sin_datos",
        dolares: [],
        monedas: [],
        detalle_estado: "Sin conexión a internet y sin cotizaciones guardadas.",
      };
      cacheDivisasMem = { data: vacio, ts: Date.now() };
      return vacio;
    } catch {
      const local = leerCacheDivisasLocal();
      if (local && (local.dolares?.length || local.monedas?.length)) {
        const offline = {
          ...local,
          disponible: true,
          en_linea: false,
          desactualizado: true,
          origen: "cache_offline",
          detalle_estado: "Sin conexión con el servidor. Mostrando última cotización guardada.",
        };
        cacheDivisasMem = { data: offline, ts: Date.now() };
        return offline;
      }
      return {
        disponible: false,
        en_linea: false,
        desactualizado: false,
        origen: "sin_datos",
        dolares: [],
        monedas: [],
        detalle_estado: "Sin conexión disponible.",
      };
    } finally {
      promesasDivisasEnVuelo.delete(claveVuelo);
    }
  })();

  promesasDivisasEnVuelo.set(claveVuelo, tarea);
  return tarea;
}

function todasLasCotizacionesDisponibles(datosDivisas) {
  const dolares = (datosDivisas?.dolares || []).map((d) => ({
    ...d,
    etiqueta: d.nombre.toLowerCase().includes("dólar") || d.nombre.toLowerCase().includes("dolar")
      ? d.nombre
      : `Dólar ${d.nombre}`,
  }));
  const monedas = (datosDivisas?.monedas || []).map((m) => ({
    ...m,
    etiqueta: `${m.nombre} (${m.moneda})`,
  }));
  return [...dolares, ...monedas];
}

function buscarCotizacionPorCodigo(datosDivisas, codigo) {
  const limpio = String(codigo || "blue").toLowerCase();
  const todas = todasLasCotizacionesDisponibles(datosDivisas);
  return todas.find((c) => c.codigo === limpio || c.casa === limpio) || todas[0] || null;
}

function renderOpcionesDivisa(datosDivisas, seleccionada) {
  const lista = todasLasCotizacionesDisponibles(datosDivisas);
  const opciones =
    lista.length > 0
      ? lista.map((item) => ({ codigo: item.codigo, nombre: item.etiqueta }))
      : OPCIONES_DIVISA_DEFECTO;
  const sel = String(seleccionada || "blue").toLowerCase();
  return opciones
    .map(
      (opt) =>
        `<option value="${escapeHtml(opt.codigo)}" ${opt.codigo === sel ? "selected" : ""}>${escapeHtml(opt.nombre)}</option>`
    )
    .join("");
}

function renderEstadoDivisaBadge(datosDivisas) {
  if (!datosDivisas || !datosDivisas.disponible) {
    return `<span class="badge badge-neutral">Sin conexión</span>`;
  }
  const fechaTxt = datosDivisas.ultimo_exito_en
    ? `Última actualización: ${formatearFechaHoraLocal(datosDivisas.ultimo_exito_en)}`
    : datosDivisas.detalle_estado || "";

  if (datosDivisas.en_linea && !datosDivisas.desactualizado) {
    return `<span class="badge badge-ingreso" title="${escapeHtml(fechaTxt)}">En vivo</span>`;
  }
  return `<span class="badge badge-alerta" title="${escapeHtml(fechaTxt)}">Caché local</span>`;
}

function enlazarRefrescoDivisa(el, ctx) {
  const btn = el.querySelector(".btn-refresh-divisas");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    const origHtml = btn.innerHTML;
    btn.textContent = "…";
    try {
      const res = await obtenerCotizacionesCompartidas({ forzar: true });
      if (!el.isConnected) return;
      if (res.en_linea) {
        ctx.toast("Cotizaciones actualizadas desde DolarApi.", "success");
      } else if (res.disponible) {
        ctx.toast("Sin conexión: se mantiene la última cotización guardada.", "warn");
      } else {
        ctx.toast("Sin conexión a internet ni cotizaciones previas guardadas.", "warn");
      }
      el.dispatchEvent(new CustomEvent("et:divisas-refresh", { bubbles: true }));
    } finally {
      if (el.isConnected) {
        btn.disabled = false;
        btn.innerHTML = origHtml;
      }
    }
  });
}

function renderVariacionBadge(porcentaje, invertirColor = false) {
  if (porcentaje === null || porcentaje === undefined) {
    return `<span class="badge badge-neutral">Sin base previa</span>`;
  }
  const num = Number(porcentaje);
  const texto = formatearPorcentaje(num, true);
  if (num === 0) {
    return `<span class="badge badge-neutral">${escapeHtml(texto)}</span>`;
  }
  const esBueno = invertirColor ? num < 0 : num > 0;
  const cls = esBueno ? "badge-ingreso" : "badge-egreso";
  return `<span class="badge ${cls}">${escapeHtml(texto)} vs. mes ant.</span>`;
}

export function resolverTituloWidget(widget, def, fallback = null) {
  const custom = typeof widget?.config?.titulo_custom === "string"
    ? widget.config.titulo_custom.trim()
    : "";
  if (custom) return custom;
  return fallback || def?.titulo || widget?.tipo || "Widget";
}

export function resolverIconoWidget(widget, def) {
  if (widget?.config?.mostrar_icono === false) return "";
  const custom = typeof widget?.config?.icono_custom === "string"
    ? widget.config.icono_custom.trim()
    : "";
  if (custom) return custom;
  return def?.icono || "";
}

export function renderTituloWidgetHtml(widget, def, fallback = null) {
  const icono = resolverIconoWidget(widget, def);
  const titulo = resolverTituloWidget(widget, def, fallback);
  return `${icono ? `<span class="widget-title-icon" aria-hidden="true">${escapeHtml(icono)}</span> ` : ""}${escapeHtml(titulo)}`;
}

const cacheTxMes = new Map();
const promesasTxMes = new Map();

function rangoUtcMesParaApi(mesAnio) {
  const [anioStr, mesStr] = String(mesAnio || "2026-01").split("-");
  const anio = Number(anioStr);
  const mes = Number(mesStr);
  const desde = new Date(Date.UTC(anio, mes - 1, 1, 0, 0, 0, 0)).toISOString();
  const hasta = new Date(Date.UTC(anio, mes, 0, 23, 59, 59, 999)).toISOString();
  return { desde, hasta };
}

async function obtenerTransaccionesMesCompartidas(mesAnio) {
  const ahora = Date.now();
  const cached = cacheTxMes.get(mesAnio);
  if (cached && ahora - cached.ts < 3000) {
    return cached.data;
  }
  if (promesasTxMes.has(mesAnio)) {
    return promesasTxMes.get(mesAnio);
  }
  const { desde, hasta } = rangoUtcMesParaApi(mesAnio);
  const promesa = api
    .listarTransacciones({ fecha_desde: desde, fecha_hasta: hasta, limit: 500 })
    .then((res) => {
      const lista = Array.isArray(res) ? res : [];
      cacheTxMes.set(mesAnio, { ts: Date.now(), data: lista });
      return lista;
    })
    .finally(() => {
      promesasTxMes.delete(mesAnio);
    });
  promesasTxMes.set(mesAnio, promesa);
  return promesa;
}

function evaluarExpresionAritmetica(expr) {
  const limpia = String(expr || "")
    .replace(/×/g, "*")
    .replace(/÷/g, "/")
    .replace(/,/g, ".")
    .replace(/\s+/g, "");
  if (!limpia) return 0;
  if (!/^[0-9+\-*/.%]+$/.test(limpia)) {
    throw new Error("Expresión inválida");
  }

  let pos = 0;
  const parseNumero = () => {
    let signo = 1;
    while (pos < limpia.length && (limpia[pos] === "+" || limpia[pos] === "-")) {
      if (limpia[pos] === "-") signo = -signo;
      pos++;
    }
    const inicio = pos;
    let puntos = 0;
    while (pos < limpia.length && ((limpia[pos] >= "0" && limpia[pos] <= "9") || limpia[pos] === ".")) {
      if (limpia[pos] === ".") puntos++;
      if (puntos > 1) throw new Error("Número inválido");
      pos++;
    }
    if (pos === inicio) throw new Error("Falta operando");
    let num = Number(limpia.slice(inicio, pos));
    if (!Number.isFinite(num)) throw new Error("Número fuera de rango");
    if (pos < limpia.length && limpia[pos] === "%") {
      num = num / 100;
      pos++;
    }
    return signo * num;
  };

  const parseTerm = () => {
    let val = parseNumero();
    while (pos < limpia.length && (limpia[pos] === "*" || limpia[pos] === "/")) {
      const op = limpia[pos++];
      const rhs = parseNumero();
      if (op === "*") val *= rhs;
      else {
        if (rhs === 0) throw new Error("División por cero");
        val /= rhs;
      }
    }
    return val;
  };

  let total = parseTerm();
  while (pos < limpia.length) {
    const op = limpia[pos++];
    if (op !== "+" && op !== "-") throw new Error("Operador inesperado");
    const rhs = parseTerm();
    total = op === "+" ? total + rhs : total - rhs;
  }
  if (!Number.isFinite(total)) throw new Error("Resultado inválido");
  return Math.round(total * 1e10) / 1e10;
}

export const CATALOGO_WIDGETS = {
  kpi_patrimonio: {
    tipo: "kpi_patrimonio",
    titulo: "Patrimonio Total",
    descripcion: "Saldo acumulado actual entre todas tus cuentas.",
    icono: "",
    categoria: "metricas",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const pat = dash.patrimonio;
      const exc = Number(pat.cantidad_cuentas_excluidas || 0);
      const inc = Number(pat.cantidad_cuentas_incluidas || pat.cantidad_cuentas || 0);
      const metaTexto =
        exc > 0
          ? `${inc} incluidas · ${exc} ${exc === 1 ? "excluida" : "excluidas"} del total`
          : "Saldo acumulado actual";
      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.kpi_patrimonio)}</span>
            <span class="badge badge-accent">${inc} cuentas</span>
          </div>
          <div class="kpi-value monto">${escapeHtml(formatearMoneda(pat.patrimonio_total))}</div>
          <div class="kpi-meta">${escapeHtml(metaTexto)}</div>
        </article>
      `;
    },
  },

  kpi_ingresos: {
    tipo: "kpi_ingresos",
    titulo: "Ingresos del Mes",
    descripcion: "Total de ingresos del período seleccionado y su variación mensual.",
    icono: "",
    categoria: "metricas",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const flujo = dash.flujo_mensual;
      const comp = flujo.comparacion_mes_anterior;
      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.kpi_ingresos)}</span>
            <span>${flujo.cantidad_ingresos} mov.</span>
          </div>
          <div class="kpi-value monto text-ingreso">${escapeHtml(formatearMoneda(flujo.ingresos_totales))}</div>
          <div class="kpi-meta">${renderVariacionBadge(comp?.variacion_ingresos_porcentaje, false)}</div>
        </article>
      `;
    },
  },

  kpi_egresos: {
    tipo: "kpi_egresos",
    titulo: "Egresos del Mes",
    descripcion: "Total de egresos del período seleccionado y comparación mensual.",
    icono: "",
    categoria: "metricas",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const flujo = dash.flujo_mensual;
      const comp = flujo.comparacion_mes_anterior;
      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.kpi_egresos)}</span>
            <span>${flujo.cantidad_egresos} mov.</span>
          </div>
          <div class="kpi-value monto text-egreso">${escapeHtml(formatearMoneda(flujo.egresos_totales))}</div>
          <div class="kpi-meta">${renderVariacionBadge(comp?.variacion_egresos_porcentaje, true)}</div>
        </article>
      `;
    },
  },

  kpi_balance: {
    tipo: "kpi_balance",
    titulo: "Balance Neto",
    descripcion: "Diferencia entre ingresos y egresos reales del período.",
    icono: "",
    categoria: "metricas",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const flujo = dash.flujo_mensual;
      const comp = flujo.comparacion_mes_anterior;
      const balanceNum = Number(flujo.balance_neto);
      const balanceClass = balanceNum > 0 ? "text-ingreso" : balanceNum < 0 ? "text-egreso" : "";
      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.kpi_balance)}</span>
            <span class="badge badge-neutral">Ahorro: ${escapeHtml(formatearPorcentaje(flujo.tasa_ahorro_porcentaje))}</span>
          </div>
          <div class="kpi-value monto ${balanceClass}">${escapeHtml(formatearMoneda(flujo.balance_neto))}</div>
          <div class="kpi-meta">${renderVariacionBadge(comp?.variacion_balance_porcentaje, false)}</div>
        </article>
      `;
    },
  },

  kpi_ahorro: {
    tipo: "kpi_ahorro",
    titulo: "Tasa de Ahorro",
    descripcion: "Porcentaje retenido sobre tus ingresos y variación en puntos.",
    icono: "",
    categoria: "metricas",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const flujo = dash.flujo_mensual;
      const comp = flujo.comparacion_mes_anterior;
      const tasa = flujo.tasa_ahorro_porcentaje;
      const tasaNum = tasa === null || tasa === undefined ? null : Number(tasa);
      const cls =
        tasaNum === null ? "" : tasaNum >= 20 ? "text-ingreso" : tasaNum < 0 ? "text-egreso" : "";
      const pctBar = tasaNum === null ? 0 : Math.min(100, Math.max(0, tasaNum));
      const barCls =
        tasaNum !== null && tasaNum >= 20
          ? "progress-ok"
          : tasaNum !== null && tasaNum >= 10
          ? "progress-warn"
          : "progress-danger";
      const diffPts = comp?.diferencia_tasa_ahorro_puntos;
      const diffBadge =
        diffPts === null || diffPts === undefined
          ? `<span class="badge badge-neutral">Sin base previa</span>`
          : `<span class="badge ${Number(diffPts) >= 0 ? "badge-ingreso" : "badge-egreso"}">${Number(diffPts) > 0 ? "+" : ""}${escapeHtml(String(diffPts))} pts vs. ant.</span>`;

      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.kpi_ahorro)}</span>
            <span class="badge badge-neutral">Meta ref. 20%</span>
          </div>
          <div class="kpi-value monto ${cls}">${escapeHtml(formatearPorcentaje(tasa))}</div>
          <div class="progress-track" style="height:6px;">
            <div class="progress-fill ${barCls}" style="width:${pctBar}%"></div>
          </div>
          <div class="kpi-meta">${diffBadge}</div>
        </article>
      `;
    },
  },

  grafico_evolucion: {
    tipo: "grafico_evolucion",
    titulo: "Evolución Mensual",
    descripcion: "Gráfico comparativo de ingresos y egresos de 3 a 24 meses.",
    icono: "",
    categoria: "graficos",
    varianteCard: "panel",
    tamanosPermitidos: ["lg", "xl", "full"],
    tamanoDefecto: "xl",
    unico: true,
    configDefecto: { meses: 6 },
    cargarDatos: async (widget, ctx) => {
      const meses = Number(widget.config?.meses || 6);
      if (meses === 6) return null;
      return api.evolucion({ meses, mes_hasta: ctx.state.mesSeleccionado });
    },
    render: (el, { dash, extraData, widget, ctx, onUpdateConfig }) => {
      const rangos = [3, 6, 12, 18, 24];
      const mesesActual = rangos.includes(Number(widget.config?.meses))
        ? Number(widget.config.meses)
        : 6;
      const serie = extraData?.serie || dash.evolucion_mensual.serie;

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.grafico_evolucion)}</h2>
              <span class="card-subtitle">Ingresos vs. egresos (excluye transferencias internas)</span>
            </div>
            <div class="tabs evol-range-tabs">
              ${rangos
                .map(
                  (m) =>
                    `<button type="button" class="tab-btn ${m === mesesActual ? "active" : ""}" data-meses="${m}">${m}M</button>`
                )
                .join("")}
            </div>
          </div>
          <div class="chart-box evol-chart-box"></div>
        </article>
      `;

      const evolBox = el.querySelector(".evol-chart-box");
      renderGraficoEvolucion(evolBox, serie, formatearMoneda);

      let seqLocal = 0;
      el.querySelectorAll(".evol-range-tabs button").forEach((btn) => {
        btn.addEventListener("click", async () => {
          el.querySelectorAll(".evol-range-tabs button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          const meses = Number(btn.dataset.meses || 6);
          const seq = ++seqLocal;
          try {
            const evol = await api.evolucion({
              meses,
              mes_hasta: ctx.state.mesSeleccionado,
            });
            if (seq !== seqLocal || !el.isConnected) return;
            renderGraficoEvolucion(evolBox, evol.serie, formatearMoneda);
            onUpdateConfig({ meses });
          } catch (err) {
            ctx.toast(err.message, "error");
          }
        });
      });
    },
  },

  grafico_categorias: {
    tipo: "grafico_categorias",
    titulo: "Por Categoría",
    descripcion: "Distribución porcentual en dona de egresos o ingresos por categoría.",
    icono: "",
    categoria: "graficos",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: false,
    configDefecto: { tipo: "EGRESO" },
    cargarDatos: async (widget, ctx) => {
      const tipo = widget.config?.tipo === "INGRESO" ? "INGRESO" : "EGRESO";
      if (tipo === "EGRESO") return null;
      return api.categoriasReporte({ mes_anio: ctx.state.mesSeleccionado, tipo: "INGRESO" });
    },
    render: (el, { dash, extraData, widget, ctx, onUpdateConfig }) => {
      const tipoActual = widget.config?.tipo === "INGRESO" ? "INGRESO" : "EGRESO";
      const distInicial = extraData || dash.egresos_por_categoria;

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.grafico_categorias)}</h2>
              <span class="card-subtitle">${escapeHtml(formatearMesLegible(dash.mes_anio))}</span>
            </div>
            <div class="tabs cat-tipo-tabs">
              <button type="button" class="tab-btn ${tipoActual === "EGRESO" ? "active" : ""}" data-tipo="EGRESO">Egresos</button>
              <button type="button" class="tab-btn ${tipoActual === "INGRESO" ? "active" : ""}" data-tipo="INGRESO">Ingresos</button>
            </div>
          </div>
          <div class="chart-box cat-chart-box"></div>
        </article>
      `;

      const catBox = el.querySelector(".cat-chart-box");
      const pintarDona = (dist) => {
        const items = (dist?.categorias || []).map((c, idx) => ({
          etiqueta: c.categoria_nombre,
          monto: c.monto_total,
          porcentaje: c.porcentaje_total,
          color: colorPorIndice(idx),
        }));
        renderGraficoDona(
          catBox,
          items,
          formatearMonedaCorta(dist?.total_periodo || 0),
          formatearMoneda
        );
      };
      pintarDona(distInicial);

      let seqLocal = 0;
      el.querySelectorAll(".cat-tipo-tabs button").forEach((btn) => {
        btn.addEventListener("click", async () => {
          el.querySelectorAll(".cat-tipo-tabs button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          const tipo = btn.dataset.tipo === "INGRESO" ? "INGRESO" : "EGRESO";
          const seq = ++seqLocal;
          try {
            const dist = await api.categoriasReporte({
              mes_anio: ctx.state.mesSeleccionado,
              tipo,
            });
            if (seq !== seqLocal || !el.isConnected) return;
            pintarDona(dist);
            onUpdateConfig({ tipo });
          } catch (err) {
            ctx.toast(err.message, "error");
          }
        });
      });
    },
  },

  patrimonio_tipos: {
    tipo: "patrimonio_tipos",
    titulo: "Liquidez por Tipo de Cuenta",
    descripcion: "Distribución de tu patrimonio entre bancos, billeteras y efectivo.",
    icono: "",
    categoria: "graficos",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const pat = dash.patrimonio;
      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.patrimonio_tipos, "Patrimonio por Tipo")}</h2>
              <span class="card-subtitle">${pat.por_tipo.length} tipos activos</span>
            </div>
            <a href="#cuentas" class="btn btn-ghost btn-sm">Cuentas →</a>
          </div>
          <div class="chart-box pat-tipos-box"></div>
        </article>
      `;
      const items = pat.por_tipo.map((t, idx) => ({
        etiqueta: `${t.tipo} (${t.cantidad_cuentas})`,
        monto: t.saldo_total,
        porcentaje: t.porcentaje_total,
        color: colorPorIndice(idx),
      }));
      renderGraficoDona(
        el.querySelector(".pat-tipos-box"),
        items,
        formatearMonedaCorta(pat.patrimonio_total),
        formatearMoneda
      );
    },
  },

  lista_cuentas: {
    tipo: "lista_cuentas",
    titulo: "Cuentas y Liquidez",
    descripcion: "Listado de tus cuentas con saldo actual y participación patrimonial.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const pat = dash.patrimonio;
      const vistasArs = new Set();

      const pintar = () => {
        el.innerHTML = `
          <article class="card">
            <div class="card-header">
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.lista_cuentas)}</h2>
              <a href="#cuentas" class="btn btn-ghost btn-sm">Gestionar →</a>
            </div>
            <div class="stack-list">
              ${
                pat.cuentas.length === 0
                  ? `<div class="empty-state">Aún no tenés cuentas creadas.</div>`
                  : pat.cuentas
                      .map((c) => {
                        const moneda = (c.moneda || "ARS").toUpperCase();
                        const esExtranjera = moneda !== "ARS";
                        const excluida = c.incluir_en_patrimonio === false;
                        const verArs = esExtranjera && vistasArs.has(c.id);
                        const tieneEq =
                          c.saldo_equivalente_ars !== null && c.saldo_equivalente_ars !== undefined;
                        const saldoTxt =
                          verArs && tieneEq
                            ? `≈ ${formatearMontoCuenta(c.saldo_equivalente_ars, "ARS")}`
                            : formatearMontoCuenta(c.saldo_actual, moneda);
                        const refTxt = esExtranjera
                          ? ` · ${etiquetaReferenciaCotizacion(moneda, c.referencia_cotizacion)}`
                          : "";
                        const subTxt = excluida
                          ? `${c.tipo}${refTxt}`
                          : `${c.tipo}${refTxt} · ${formatearPorcentaje(c.porcentaje_total)}`;
                        const detalleFx =
                          verArs && !tieneEq
                            ? `<div class="card-subtitle">Sin cotización ARS guardada</div>`
                            : verArs && tieneEq
                            ? `<div class="card-subtitle">Original: ${escapeHtml(formatearMontoCuenta(c.saldo_actual, moneda))}</div>`
                            : "";
                        return `
                          <div class="list-item ${excluida ? "is-excluded" : ""}">
                            <div style="min-width:0;">
                              <div class="account-name-row">
                                <strong>${escapeHtml(c.nombre)}</strong>
                                ${excluida ? `<span class="account-excluded-badge">Excluida</span>` : ""}
                              </div>
                              <div class="card-subtitle">${escapeHtml(subTxt)}</div>
                              ${detalleFx}
                            </div>
                            <div class="widget-account-right">
                              <strong class="monto">${escapeHtml(saldoTxt)}</strong>
                              ${
                                esExtranjera
                                  ? `<button type="button" class="btn btn-ghost btn-sm btn-ars-toggle ${verArs ? "is-active" : ""}" data-w-ars="${c.id}" title="Ver equivalente en ARS">
                                      ${ICONS.exchange}
                                      <span>${verArs ? escapeHtml(moneda) : "ARS"}</span>
                                    </button>`
                                  : ""
                              }
                            </div>
                          </div>
                        `;
                      })
                      .join("")
              }
            </div>
          </article>
        `;

        el.querySelectorAll("[data-w-ars]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const id = Number(btn.dataset.wArs);
            if (vistasArs.has(id)) {
              vistasArs.delete(id);
            } else {
              vistasArs.add(id);
            }
            pintar();
          });
        });
      };

      pintar();
    },
  },

  presupuestos_mes: {
    tipo: "presupuestos_mes",
    titulo: "Presupuestos del Mes",
    descripcion: "Seguimiento visual de límites mensuales y categorías excedidas.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const pres = dash.presupuestos;
      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.presupuestos_mes)}</h2>
              <span class="card-subtitle">${pres.cantidad_presupuestos} activos · ${pres.cantidad_excedidos} excedidos</span>
            </div>
            <a href="#presupuestos" class="btn btn-ghost btn-sm">Ver todos →</a>
          </div>
          <div class="stack-list">
            ${
              pres.detalle.length === 0
                ? `<div class="empty-state">No hay presupuestos configurados para este mes.</div>`
                : pres.detalle
                    .slice(0, 5)
                    .map((p) => {
                      const pct = Math.min(100, Math.max(0, Number(p.porcentaje_consumido)));
                      const barCls = p.excedido
                        ? "progress-danger"
                        : Number(p.porcentaje_consumido) >= 80
                        ? "progress-warn"
                        : "progress-ok";
                      return `
                        <div class="list-item" style="flex-direction:column;align-items:stretch;gap:6px;">
                          <div style="display:flex;justify-content:space-between;gap:8px;">
                            <strong>${escapeHtml(p.categoria_nombre)}</strong>
                            <span class="tabular ${p.excedido ? "text-egreso" : "text-muted"}">
                              ${escapeHtml(formatearMoneda(p.monto_gastado))} / ${escapeHtml(formatearMoneda(p.monto_limite))}
                            </span>
                          </div>
                          <div class="progress-track">
                            <div class="progress-fill ${barCls}" style="width:${pct}%"></div>
                          </div>
                        </div>
                      `;
                    })
                    .join("")
            }
          </div>
        </article>
      `;
    },
  },

  ultimos_movimientos: {
    tipo: "ultimos_movimientos",
    titulo: "Últimos Movimientos",
    descripcion: "Las transacciones más recientes del mes seleccionado.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget, ctx }) => {
      const cuentasObjMap = new Map(ctx.state.cuentas.map((c) => [c.id, c]));
      const cuentasMap = new Map(ctx.state.cuentas.map((c) => [c.id, c.nombre]));
      const categoriasMap = new Map(ctx.state.categorias.map((c) => [c.id, c.nombre]));
      const txs = dash.ultimas_transacciones || [];

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.ultimos_movimientos)}</h2>
            <a href="#movimientos" class="btn btn-ghost btn-sm">Ver todos →</a>
          </div>
          <div class="stack-list">
            ${
              txs.length === 0
                ? `<div class="empty-state">Sin transacciones registradas en este mes.</div>`
                : txs
                    .map((tx) => {
                      const esIng = tx.tipo === "INGRESO";
                      const signo = esIng ? "+" : "-";
                      const cls = esIng ? "text-ingreso" : "text-egreso";
                      const ctaNom = cuentasMap.get(tx.cuenta_id) || `#${tx.cuenta_id}`;
                      const ctaMoneda = cuentasObjMap.get(tx.cuenta_id)?.moneda || "ARS";
                      const catNom = categoriasMap.get(tx.categoria_id) || `#${tx.categoria_id}`;
                      return `
                        <div class="list-item">
                          <div style="min-width:0;">
                            <strong style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(tx.motivo)}</strong>
                            <div class="card-subtitle">${escapeHtml(ctaNom)} · ${escapeHtml(catNom)} · ${escapeHtml(formatearFechaHoraLocal(tx.fecha))}</div>
                          </div>
                          <strong class="monto ${cls}" style="flex-shrink:0;">${signo}${escapeHtml(formatearMontoCuenta(tx.monto, ctaMoneda))}</strong>
                        </div>
                      `;
                    })
                    .join("")
            }
          </div>
        </article>
      `;
    },
  },

  accesos_rapidos: {
    tipo: "accesos_rapidos",
    titulo: "Acciones Rápidas",
    descripcion: "Atajos directos para cargar ingresos, egresos, transferencias o cuentas.",
    icono: "",
    categoria: "utilidades",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { widget, ctx }) => {
      const iaDisponible = ctx.state.estadoIA && ctx.state.estadoIA.disponible === true;
      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.accesos_rapidos)}</h2>
              <span class="card-subtitle">Atajos directos de carga</span>
            </div>
          </div>
          <div class="quick-actions-grid">
            <button type="button" class="btn btn-secondary" data-act="EGRESO">- Egreso</button>
            <button type="button" class="btn btn-secondary" data-act="INGRESO">+ Ingreso</button>
            <button type="button" class="btn btn-secondary" data-act="TRANSFERENCIA">Transferir</button>
            <button type="button" class="btn btn-secondary" data-act="CUENTA">Nueva cuenta</button>
            ${
              iaDisponible
                ? `<button type="button" class="btn btn-secondary" style="grid-column:1 / -1;" data-act="IA">Diagnóstico IA</button>`
                : ""
            }
          </div>
        </article>
      `;

      el.querySelectorAll("button[data-act]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const act = btn.dataset.act;
          if (act === "CUENTA") ctx.abrirModalNuevaCuenta();
          else if (act === "IA") ctx.analizarMesDesdeDashboard();
          else ctx.openNuevoMovimiento(act);
        });
      });
    },
  },

  dolar_casa: {
    tipo: "dolar_casa",
    titulo: "Cotización Individual (Blue / MEP / Divisa)",
    descripcion: "Tarjeta puntual para seguir Dólar Blue, MEP, Oficial, CCL, Cripto o Euro.",
    icono: "",
    categoria: "mercados",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: false,
    configDefecto: { codigo: "blue" },
    cargarDatos: async () => obtenerCotizacionesCompartidas(),
    render: (el, { extraData, widget, ctx, onUpdateConfig }) => {
      const datos = extraData;
      const codigoCfg = String(widget.config?.codigo || "blue").toLowerCase();

      if (!datos || !datos.disponible) {
        el.innerHTML = `
          <article class="card">
            <div class="card-header">
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.dolar_casa, "Cotización Divisa")}</h2>
              <div class="divisa-header-actions">
                ${renderEstadoDivisaBadge(datos)}
                <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Reintentar conexión">${ICONS.refresh}</button>
              </div>
            </div>
            <div class="empty-state" style="padding:14px 8px;">
              Sin conexión a internet y sin datos guardados aún.
            </div>
          </article>
        `;
        enlazarRefrescoDivisa(el, ctx);
        return;
      }

      const item = buscarCotizacionPorCodigo(datos, codigoCfg);
      if (!item) {
        el.innerHTML = `<article class="card empty-state">Cotización no disponible.</article>`;
        return;
      }

      const brechaHtml =
        item.brecha_oficial_porcentaje !== null &&
        item.brecha_oficial_porcentaje !== undefined &&
        item.casa !== "oficial"
          ? `<span class="badge badge-neutral">Brecha: ${escapeHtml(formatearPorcentaje(item.brecha_oficial_porcentaje, true))}</span>`
          : "";

      const tituloCustomHtml = widget.config?.titulo_custom
        ? `<div class="card-subtitle" style="font-weight:700;margin-bottom:6px;">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.dolar_casa)}</div>`
        : "";

      el.innerHTML = `
        <article class="card">
          ${tituloCustomHtml}
          <div class="card-header" style="margin-bottom:10px;">
            <select class="divisa-inline-select sel-codigo-divisa" aria-label="Elegir cotización">
              ${renderOpcionesDivisa(datos, item.codigo)}
            </select>
            <div class="divisa-header-actions">
              ${renderEstadoDivisaBadge(datos)}
              <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Actualizar cotización">${ICONS.refresh}</button>
            </div>
          </div>
          <div class="divisa-rates-row">
            <div class="divisa-rate-cell">
              <span class="card-subtitle">Compra</span>
              <strong class="monto">${escapeHtml(formatearMonedaCodigo(item.compra, "ARS"))}</strong>
            </div>
            <div class="divisa-rate-cell">
              <span class="card-subtitle">Venta</span>
              <strong class="monto text-ingreso">${escapeHtml(formatearMonedaCodigo(item.venta, "ARS"))}</strong>
            </div>
          </div>
          <div class="kpi-meta" style="margin-top:10px;justify-content:space-between;">
            ${brechaHtml}
            <span class="card-subtitle">${escapeHtml(formatearFechaHoraLocal(item.fecha_actualizacion || datos.ultimo_exito_en))}</span>
          </div>
        </article>
      `;

      enlazarRefrescoDivisa(el, ctx);
      el.querySelector(".sel-codigo-divisa")?.addEventListener("change", (e) => {
        const nuevoCodigo = e.target.value;
        onUpdateConfig({ codigo: nuevoCodigo });
        if (widget.config) widget.config.codigo = nuevoCodigo;
        CATALOGO_WIDGETS.dolar_casa.render(el, { extraData: datos, widget, ctx, onUpdateConfig });
      });
    },
  },

  pizarra_dolares: {
    tipo: "pizarra_dolares",
    titulo: "Pizarra de Dólares",
    descripcion: "Todas las cotizaciones del dólar en Argentina (Blue, Oficial, MEP, CCL, Cripto).",
    icono: "",
    categoria: "mercados",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "lg",
    unico: true,
    configDefecto: {},
    cargarDatos: async () => obtenerCotizacionesCompartidas(),
    render: (el, { extraData, widget, ctx }) => {
      const datos = extraData;
      const lista = datos?.dolares || [];

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.pizarra_dolares, "Pizarra de Dólares (ARS)")}</h2>
              <span class="card-subtitle">${escapeHtml(datos?.ultimo_exito_en ? `Act. ${formatearFechaHoraLocal(datos.ultimo_exito_en)}` : "Fuente: DolarApi.com")}</span>
            </div>
            <div class="divisa-header-actions">
              ${renderEstadoDivisaBadge(datos)}
              <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Actualizar cotizaciones">${ICONS.refresh}</button>
            </div>
          </div>
          ${
            !datos?.disponible || lista.length === 0
              ? `<div class="empty-state">Sin conexión a internet y sin cotizaciones de dólar guardadas.</div>`
              : `
            <div class="stack-list">
              ${lista
                .map((d) => {
                  const brechaBadge =
                    d.brecha_oficial_porcentaje !== null &&
                    d.brecha_oficial_porcentaje !== undefined &&
                    d.casa !== "oficial"
                      ? `<span class="badge badge-neutral">${escapeHtml(formatearPorcentaje(d.brecha_oficial_porcentaje, true))}</span>`
                      : "";
                  return `
                    <div class="list-item divisa-board-row">
                      <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                        <strong>${escapeHtml(d.nombre)}</strong>
                        ${brechaBadge}
                      </div>
                      <div class="divisa-board-prices">
                        <span class="card-subtitle">C: <strong class="monto">${escapeHtml(formatearMonedaCodigo(d.compra, "ARS"))}</strong></span>
                        <span class="card-subtitle">V: <strong class="monto text-ingreso">${escapeHtml(formatearMonedaCodigo(d.venta, "ARS"))}</strong></span>
                      </div>
                    </div>
                  `;
                })
                .join("")}
            </div>
          `
          }
        </article>
      `;

      enlazarRefrescoDivisa(el, ctx);
    },
  },

  cotizaciones_monedas: {
    tipo: "cotizaciones_monedas",
    titulo: "Otras Monedas (EUR / BRL)",
    descripcion: "Cotización en pesos de Euro, Real Brasileño, Peso Chileno y Uruguayo.",
    icono: "",
    categoria: "mercados",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: async () => obtenerCotizacionesCompartidas(),
    render: (el, { extraData, widget, ctx }) => {
      const datos = extraData;
      const lista = datos?.monedas || [];

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.cotizaciones_monedas, "Monedas Regionales y Euro")}</h2>
              <span class="card-subtitle">${escapeHtml(datos?.ultimo_exito_en ? `Act. ${formatearFechaHoraLocal(datos.ultimo_exito_en)}` : "Fuente: DolarApi.com")}</span>
            </div>
            <div class="divisa-header-actions">
              ${renderEstadoDivisaBadge(datos)}
              <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Actualizar cotizaciones">${ICONS.refresh}</button>
            </div>
          </div>
          ${
            !datos?.disponible || lista.length === 0
              ? `<div class="empty-state">Sin conexión a internet y sin monedas extranjeras guardadas.</div>`
              : `
            <div class="stack-list">
              ${lista
                .map(
                  (m) => `
                  <div class="list-item divisa-board-row">
                    <div>
                      <strong>${escapeHtml(m.nombre)}</strong>
                      <span class="badge badge-accent">${escapeHtml(m.moneda)}</span>
                    </div>
                    <div class="divisa-board-prices">
                      <span class="card-subtitle">C: <strong class="monto">${escapeHtml(formatearMonedaCodigo(m.compra, "ARS"))}</strong></span>
                      <span class="card-subtitle">V: <strong class="monto text-ingreso">${escapeHtml(formatearMonedaCodigo(m.venta, "ARS"))}</strong></span>
                    </div>
                  </div>
                `
                )
                .join("")}
            </div>
          `
          }
        </article>
      `;

      enlazarRefrescoDivisa(el, ctx);
    },
  },

  conversor_divisas: {
    tipo: "conversor_divisas",
    titulo: "Conversor Cambiario",
    descripcion: "Calculadora rápida entre pesos argentinos y Dólar Blue, MEP, Oficial o Euro.",
    icono: "",
    categoria: "mercados",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: { codigo: "blue", direccion: "A_ARS", punta: "venta", monto: 100 },
    cargarDatos: async () => obtenerCotizacionesCompartidas(),
    render: (el, { extraData, widget, ctx, onUpdateConfig }) => {
      const datos = extraData;
      const cfg = {
        codigo: String(widget.config?.codigo || "blue").toLowerCase(),
        direccion: widget.config?.direccion === "DESDE_ARS" ? "DESDE_ARS" : "A_ARS",
        punta: ["compra", "venta", "promedio"].includes(widget.config?.punta)
          ? widget.config.punta
          : "venta",
        monto: Number.isFinite(Number(widget.config?.monto)) ? Number(widget.config.monto) : 100,
      };

      if (!datos || !datos.disponible) {
        el.innerHTML = `
          <article class="card">
            <div class="card-header">
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.conversor_divisas)}</h2>
              <div class="divisa-header-actions">
                ${renderEstadoDivisaBadge(datos)}
                <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Reintentar">${ICONS.refresh}</button>
              </div>
            </div>
            <div class="empty-state">Necesitás al menos una carga de cotizaciones para usar el conversor.</div>
          </article>
        `;
        enlazarRefrescoDivisa(el, ctx);
        return;
      }

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.conversor_divisas)}</h2>
            <div class="divisa-header-actions">
              ${renderEstadoDivisaBadge(datos)}
              <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Actualizar cotización">${ICONS.refresh}</button>
            </div>
          </div>

          <div class="conversor-grid">
            <div class="form-field">
              <label>Monto</label>
              <input type="number" step="0.01" min="0" class="input conv-monto" value="${escapeHtml(String(cfg.monto))}">
            </div>
            <div class="form-field">
              <label>Cotización</label>
              <select class="input conv-codigo">
                ${renderOpcionesDivisa(datos, cfg.codigo)}
              </select>
            </div>
            <div class="form-field">
              <label>Tipo de cambio</label>
              <select class="input conv-punta">
                <option value="venta" ${cfg.punta === "venta" ? "selected" : ""}>Venta</option>
                <option value="compra" ${cfg.punta === "compra" ? "selected" : ""}>Compra</option>
                <option value="promedio" ${cfg.punta === "promedio" ? "selected" : ""}>Promedio</option>
              </select>
            </div>
            <div class="form-field" style="justify-content:flex-end;">
              <button type="button" class="btn btn-secondary conv-invertir" title="Invertir conversión">⇄ Invertir</button>
            </div>
          </div>

          <div class="conversor-result-box">
            <div class="card-subtitle conv-etiqueta-dir"></div>
            <div class="kpi-value monto text-accent conv-resultado">—</div>
            <div class="card-subtitle conv-tasa-ref"></div>
          </div>
        </article>
      `;

      const inpMonto = el.querySelector(".conv-monto");
      const selCodigo = el.querySelector(".conv-codigo");
      const selPunta = el.querySelector(".conv-punta");
      const btnInv = el.querySelector(".conv-invertir");
      const outDir = el.querySelector(".conv-etiqueta-dir");
      const outRes = el.querySelector(".conv-resultado");
      const outRef = el.querySelector(".conv-tasa-ref");

      const recalcular = () => {
        const item = buscarCotizacionPorCodigo(datos, cfg.codigo);
        if (!item) return;
        const compraNum = item.compra !== null ? Number(item.compra) : null;
        const ventaNum = item.venta !== null ? Number(item.venta) : null;
        let tasa = ventaNum ?? compraNum;
        if (cfg.punta === "compra") tasa = compraNum ?? ventaNum;
        else if (cfg.punta === "promedio" && compraNum && ventaNum) tasa = (compraNum + ventaNum) / 2;

        const montoNum = Math.max(0, Number(inpMonto.value || 0));
        if (!tasa || tasa <= 0) {
          outRes.textContent = "Sin cotización";
          outRef.textContent = "";
          return;
        }

        if (cfg.direccion === "A_ARS") {
          const ars = montoNum * tasa;
          outDir.textContent = `${formatearMonedaCodigo(montoNum, item.moneda)} (${item.nombre}) equivalen a:`;
          outRes.textContent = formatearMonedaCodigo(ars, "ARS");
        } else {
          const div = montoNum / tasa;
          outDir.textContent = `${formatearMonedaCodigo(montoNum, "ARS")} equivalen a (${item.nombre}):`;
          outRes.textContent = formatearMonedaCodigo(div, item.moneda);
        }
        outRef.textContent = `Tasa aplicada (${cfg.punta}): 1 ${item.moneda} = ${formatearMonedaCodigo(tasa, "ARS")}`;
      };

      const persistir = () => {
        if (widget.config) Object.assign(widget.config, cfg);
        onUpdateConfig({ ...cfg });
      };

      inpMonto.addEventListener("input", () => {
        cfg.monto = Number(inpMonto.value || 0);
        recalcular();
        persistir();
      });
      selCodigo.addEventListener("change", () => {
        cfg.codigo = selCodigo.value;
        recalcular();
        persistir();
      });
      selPunta.addEventListener("change", () => {
        cfg.punta = selPunta.value;
        recalcular();
        persistir();
      });
      btnInv.addEventListener("click", () => {
        cfg.direccion = cfg.direccion === "A_ARS" ? "DESDE_ARS" : "A_ARS";
        recalcular();
        persistir();
      });

      enlazarRefrescoDivisa(el, ctx);
      recalcular();
    },
  },

  patrimonio_en_divisa: {
    tipo: "patrimonio_en_divisa",
    titulo: "Patrimonio en Divisa",
    descripcion: "Muestra tu patrimonio total y balance del mes valuados en dólar o euro.",
    icono: "",
    categoria: "mercados",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: false,
    configDefecto: { codigo: "blue" },
    cargarDatos: async () => obtenerCotizacionesCompartidas(),
    render: (el, { dash, extraData, widget, ctx, onUpdateConfig }) => {
      const datos = extraData;
      const codigoCfg = String(widget.config?.codigo || "blue").toLowerCase();

      if (!datos || !datos.disponible) {
        el.innerHTML = `
          <article class="card">
            <div class="card-header">
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.patrimonio_en_divisa)}</h2>
              <div class="divisa-header-actions">
                ${renderEstadoDivisaBadge(datos)}
                <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Reintentar">${ICONS.refresh}</button>
              </div>
            </div>
            <div class="empty-state" style="padding:14px 8px;">
              Sin cotización guardada para valuar tu patrimonio.
            </div>
          </article>
        `;
        enlazarRefrescoDivisa(el, ctx);
        return;
      }

      const item = buscarCotizacionPorCodigo(datos, codigoCfg);
      const tasa = Number(item?.venta ?? item?.compra ?? 0);
      const patArs = Number(dash.patrimonio?.patrimonio_total || 0);
      const balArs = Number(dash.flujo_mensual?.balance_neto || 0);

      const patDiv = tasa > 0 ? patArs / tasa : null;
      const balDiv = tasa > 0 ? balArs / tasa : null;

      el.innerHTML = `
        <article class="card">
          <div class="card-header" style="margin-bottom:10px;">
            <select class="divisa-inline-select sel-pat-divisa" aria-label="Elegir cotización de valuación">
              ${renderOpcionesDivisa(datos, item?.codigo || codigoCfg)}
            </select>
            <div class="divisa-header-actions">
              ${renderEstadoDivisaBadge(datos)}
              <button type="button" class="btn btn-ghost btn-sm btn-refresh-divisas" title="Actualizar cotización">${ICONS.refresh}</button>
            </div>
          </div>
          <div class="card-subtitle">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.patrimonio_en_divisa, "Patrimonio equivalente")}</div>
          <div class="kpi-value monto text-accent" style="margin:4px 0;">
            ${escapeHtml(formatearMonedaCodigo(patDiv, item?.moneda || "USD", { respetarPrivacidad: true }))}
          </div>
          <div class="kpi-meta" style="justify-content:space-between;">
            <span>Balance mes: <strong class="monto">${escapeHtml(formatearMonedaCodigo(balDiv, item?.moneda || "USD", { respetarPrivacidad: true }))}</strong></span>
            <span>Ref: ${escapeHtml(formatearMonedaCodigo(tasa, "ARS"))}</span>
          </div>
        </article>
      `;

      enlazarRefrescoDivisa(el, ctx);
      el.querySelector(".sel-pat-divisa")?.addEventListener("change", (e) => {
        const nuevoCodigo = e.target.value;
        onUpdateConfig({ codigo: nuevoCodigo });
        if (widget.config) widget.config.codigo = nuevoCodigo;
        CATALOGO_WIDGETS.patrimonio_en_divisa.render(el, {
          dash,
          extraData: datos,
          widget,
          ctx,
          onUpdateConfig,
        });
      });
    },
  },

  resumen_ahorros: {
    tipo: "resumen_ahorros",
    titulo: "Mis Ahorros y Metas",
    descripcion: "Muestra tus alcancías, metas, hitos próximos y saldo libre disponible.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: false,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget, ctx, onUpdateConfig }) => {
      const resumen = dash.ahorros || {
        total_ahorrado: "0.00",
        saldo_libre_disponible: dash.patrimonio?.patrimonio_total || "0.00",
        detalle: [],
      };
      const lista = resumen.detalle || [];
      const filtroId = widget.config?.ahorro_id ? Number(widget.config.ahorro_id) : null;
      const seleccionados = filtroId ? lista.filter((a) => a.id === filtroId) : lista;
      const opcionesSelect = [
        `<option value="">Todos (${lista.length})</option>`,
        ...lista.map(
          (a) =>
            `<option value="${a.id}" ${a.id === filtroId ? "selected" : ""}>${escapeHtml(a.icono ? `${a.icono} ` : "")}${escapeHtml(a.nombre)}</option>`
        ),
      ].join("");

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div style="min-width:0;">
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.resumen_ahorros)}</h2>
              <span class="card-subtitle">
                Total: <strong class="monto text-ingreso">${escapeHtml(formatearMoneda(resumen.total_ahorrado))}</strong> ·
                Libre: <strong class="monto">${escapeHtml(formatearMoneda(resumen.saldo_libre_disponible))}</strong>
              </span>
            </div>
            <div class="divisa-header-actions">
              ${
                lista.length > 0
                  ? `<select class="divisa-inline-select sel-widget-ahorro" aria-label="Filtrar ahorro">${opcionesSelect}</select>`
                  : ""
              }
              <a href="#ahorros" class="btn btn-ghost btn-sm">Ver →</a>
            </div>
          </div>
          ${
            lista.length === 0
              ? `<div class="empty-state" style="padding:14px 8px;">No tenés ahorros creados. <a href="#ahorros">Creá tu primer ahorro →</a></div>`
              : seleccionados.length === 0
              ? `<div class="empty-state" style="padding:14px 8px;">El ahorro seleccionado ya no existe. Elegí otro en el selector.</div>`
              : `
            <div class="stack-list">
              ${seleccionados
                .slice(0, 6)
                .map((a) => {
                  const pct = a.tiene_meta
                    ? Math.min(100, Math.max(0, Number(a.porcentaje_progreso || 0)))
                    : a.porcentaje_proximo_hito !== null && a.porcentaje_proximo_hito !== undefined
                    ? Math.min(100, Math.max(0, Number(a.porcentaje_proximo_hito)))
                    : 100;
                  const sub = a.tiene_meta
                    ? `Meta: ${formatearMoneda(a.monto_objetivo)} (${formatearPorcentaje(a.porcentaje_progreso)})`
                    : a.proximo_hito_titulo
                    ? `Próx. hito: ${a.proximo_hito_titulo} (${formatearMoneda(a.proximo_hito_monto)})`
                    : `${a.hitos_alcanzados}/${a.hitos_totales} hitos`;
                  return `
                    <div class="list-item" style="flex-direction:column;align-items:stretch;gap:6px;">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                        <strong style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
                          ${a.icono ? `${escapeHtml(a.icono)} ` : ""}${escapeHtml(a.nombre)}
                        </strong>
                        <div style="display:inline-flex;align-items:center;gap:6px;flex-shrink:0;">
                          <strong class="monto" style="color:${escapeHtml(a.color || "#10b981")};">${escapeHtml(formatearMoneda(a.monto_actual))}</strong>
                          <button type="button" class="btn btn-secondary btn-sm" data-quick-dep="${a.id}" title="Depositar en este ahorro">+</button>
                        </div>
                      </div>
                      ${
                        a.tiene_meta || a.proximo_hito_titulo
                          ? `<div class="progress-track" style="height:6px;"><div class="progress-fill" style="width:${pct}%;background:${escapeHtml(a.color || "#10b981")};"></div></div>`
                          : ""
                      }
                      <div class="card-subtitle">${escapeHtml(sub)}</div>
                    </div>
                  `;
                })
                .join("")}
            </div>
          `
          }
        </article>
      `;

      el.querySelector(".sel-widget-ahorro")?.addEventListener("change", (e) => {
        const val = e.target.value ? Number(e.target.value) : null;
        if (widget.config) widget.config.ahorro_id = val;
        onUpdateConfig({ ahorro_id: val });
        CATALOGO_WIDGETS.resumen_ahorros.render(el, { dash, widget, ctx, onUpdateConfig });
      });

      el.querySelectorAll("button[data-quick-dep]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const ah = lista.find((x) => x.id === Number(btn.dataset.quickDep));
          if (!ah) return;
          abrirModalMovimientoAhorro(
            ah,
            "DEPOSITO",
            resumen.saldo_libre_disponible,
            ctx,
            () => ctx.refreshAll()
          );
        });
      });
    },
  },

  anotador: {
    tipo: "anotador",
    titulo: "Anotador Rápido",
    descripcion: "Bloc de notas rápidas guardado automáticamente en el servidor.",
    icono: "",
    categoria: "utilidades",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: false,
    configDefecto: { nota: "" },
    cargarDatos: null,
    render: (el, { widget, onUpdateConfig }) => {
      const notaActual = typeof widget.config?.nota === "string" ? widget.config.nota : "";
      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.anotador)}</h2>
            <span class="card-subtitle notepad-status">${notaActual.length}/4000</span>
          </div>
          <textarea class="input widget-notepad" maxlength="4000" placeholder="Escribí recordatorios, ideas o notas financieras...">${escapeHtml(notaActual)}</textarea>
        </article>
      `;
      const ta = el.querySelector(".widget-notepad");
      const statusEl = el.querySelector(".notepad-status");
      ta?.addEventListener("input", () => {
        const val = ta.value;
        if (widget.config) widget.config.nota = val;
        if (statusEl) statusEl.textContent = `${val.length}/4000 · Guardado`;
        onUpdateConfig({ nota: val });
      });
    },
  },

  reloj: {
    tipo: "reloj",
    titulo: "Reloj y Fecha",
    descripcion: "Hora y fecha en vivo con formato 24h/12h y segundos opcionales.",
    icono: "",
    categoria: "utilidades",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: false,
    configDefecto: { formato24: true, mostrar_segundos: true },
    cargarDatos: null,
    render: (el, { widget, onUpdateConfig }) => {
      let formato24 = widget.config?.formato24 !== false;
      let mostrarSeg = widget.config?.mostrar_segundos !== false;

      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.reloj)}</span>
            <div style="display:inline-flex;gap:4px;">
              <button type="button" class="btn btn-ghost btn-sm btn-reloj-fmt" style="padding:2px 6px;font-size:11px;">${formato24 ? "24h" : "12h"}</button>
              <button type="button" class="btn btn-ghost btn-sm btn-reloj-seg" style="padding:2px 6px;font-size:11px;">${mostrarSeg ? ":ss" : "min"}</button>
            </div>
          </div>
          <div class="widget-clock-time tabular">--:--</div>
          <div class="kpi-meta widget-clock-date">Cargando fecha...</div>
        </article>
      `;

      const timeEl = el.querySelector(".widget-clock-time");
      const dateEl = el.querySelector(".widget-clock-date");
      const btnFmt = el.querySelector(".btn-reloj-fmt");
      const btnSeg = el.querySelector(".btn-reloj-seg");

      const pintarHora = () => {
        const ahora = new Date();
        timeEl.textContent = ahora.toLocaleTimeString("es-AR", {
          hour: "2-digit",
          minute: "2-digit",
          ...(mostrarSeg ? { second: "2-digit" } : {}),
          hour12: !formato24,
        });
        dateEl.textContent = ahora.toLocaleDateString("es-AR", {
          weekday: "long",
          day: "numeric",
          month: "short",
          year: "numeric",
        });
      };

      pintarHora();
      const timer = setInterval(() => {
        if (!el.isConnected) {
          clearInterval(timer);
          return;
        }
        pintarHora();
      }, 1000);

      btnFmt?.addEventListener("click", () => {
        formato24 = !formato24;
        btnFmt.textContent = formato24 ? "24h" : "12h";
        if (widget.config) widget.config.formato24 = formato24;
        onUpdateConfig({ formato24 });
        pintarHora();
      });

      btnSeg?.addEventListener("click", () => {
        mostrarSeg = !mostrarSeg;
        btnSeg.textContent = mostrarSeg ? ":ss" : "min";
        if (widget.config) widget.config.mostrar_segundos = mostrarSeg;
        onUpdateConfig({ mostrar_segundos: mostrarSeg });
        pintarHora();
      });
    },
  },

  lista_tareas: {
    tipo: "lista_tareas",
    titulo: "Lista de Tareas",
    descripcion: "Checklist interactivo con casillas de verificación para pendientes o compras.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: false,
    configDefecto: { items: [] },
    cargarDatos: null,
    render: (el, { widget, ctx, onUpdateConfig }) => {
      const items = Array.isArray(widget.config?.items)
        ? widget.config.items.map((x) => ({ id: String(x.id), texto: String(x.texto), hecho: Boolean(x.hecho) }))
        : [];

      const guardarItems = () => {
        const copia = items.map((x) => ({ ...x }));
        if (widget.config) widget.config.items = copia;
        onUpdateConfig({ items: copia });
      };

      const pintar = () => {
        const hechos = items.filter((i) => i.hecho).length;
        el.innerHTML = `
          <article class="card">
            <div class="card-header">
              <div>
                <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.lista_tareas)}</h2>
                <span class="card-subtitle">${hechos} / ${items.length} completadas</span>
              </div>
              ${
                hechos > 0
                  ? `<button type="button" class="btn btn-ghost btn-sm btn-chk-limpiar">Limpiar hechas</button>`
                  : ""
              }
            </div>
            <form class="inline-add-form form-chk-add" style="margin-bottom:10px;">
              <input type="text" class="input inp-chk-nuevo" maxlength="160" placeholder="Nuevo ítem..." required>
              <button type="submit" class="btn btn-primary btn-sm">+</button>
            </form>
            ${
              items.length === 0
                ? `<div class="empty-state" style="padding:12px 8px;">Lista vacía. Agregá tu primer pendiente.</div>`
                : `
              <div class="widget-checklist">
                ${items
                  .map(
                    (it) => `
                  <div class="checklist-item ${it.hecho ? "is-done" : ""}">
                    <label class="checklist-label">
                      <input type="checkbox" data-chk-id="${escapeHtml(it.id)}" ${it.hecho ? "checked" : ""}>
                      <span>${escapeHtml(it.texto)}</span>
                    </label>
                    <button type="button" class="btn btn-ghost btn-sm" data-del-chk="${escapeHtml(it.id)}" title="Quitar">${ICONS.close}</button>
                  </div>
                `
                  )
                  .join("")}
              </div>
            `
            }
          </article>
        `;

        el.querySelector(".form-chk-add")?.addEventListener("submit", (e) => {
          e.preventDefault();
          if (items.length >= 60) {
            ctx.toast("Máximo 60 elementos por lista.", "warn");
            return;
          }
          const inp = el.querySelector(".inp-chk-nuevo");
          const texto = inp.value.trim();
          if (!texto) return;
          items.push({
            id: `i_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
            texto,
            hecho: false,
          });
          guardarItems();
          pintar();
          el.querySelector(".inp-chk-nuevo")?.focus();
        });

        el.querySelectorAll("input[data-chk-id]").forEach((chk) => {
          chk.addEventListener("change", () => {
            const it = items.find((x) => x.id === chk.dataset.chkId);
            if (!it) return;
            it.hecho = chk.checked;
            guardarItems();
            pintar();
          });
        });

        el.querySelectorAll("button[data-del-chk]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const idx = items.findIndex((x) => x.id === btn.dataset.delChk);
            if (idx >= 0) {
              items.splice(idx, 1);
              guardarItems();
              pintar();
            }
          });
        });

        el.querySelector(".btn-chk-limpiar")?.addEventListener("click", () => {
          for (let i = items.length - 1; i >= 0; i--) {
            if (items[i].hecho) items.splice(i, 1);
          }
          guardarItems();
          pintar();
        });
      };

      pintar();
    },
  },

  vencimientos: {
    tipo: "vencimientos",
    titulo: "Vencimientos y Pagos",
    descripcion: "Agenda de pagos fijos mensuales con alerta de vencimiento y check por mes.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: false,
    configDefecto: { vencimientos: [] },
    cargarDatos: null,
    render: (el, { widget, ctx, onUpdateConfig }) => {
      const lista = Array.isArray(widget.config?.vencimientos)
        ? widget.config.vencimientos.map((v) => ({
            id: String(v.id),
            titulo: String(v.titulo),
            dia_mes: Number(v.dia_mes) || 1,
            monto: Number(v.monto) || 0,
            meses_pagados: Array.isArray(v.meses_pagados) ? [...v.meses_pagados] : [],
          }))
        : [];
      let formVisible = false;
      const mes = ctx.state.mesSeleccionado;
      const hoy = new Date();
      const mesHoy = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}`;
      const esMesActual = mes === mesHoy;

      const guardar = () => {
        const copia = lista.map((v) => ({ ...v, meses_pagados: [...v.meses_pagados] }));
        if (widget.config) widget.config.vencimientos = copia;
        onUpdateConfig({ vencimientos: copia });
      };

      const pintar = () => {
        const ordenados = [...lista].sort((a, b) => a.dia_mes - b.dia_mes);
        const totalMes = ordenados.reduce((acc, v) => acc + v.monto, 0);
        const totalPend = ordenados
          .filter((v) => !v.meses_pagados.includes(mes))
          .reduce((acc, v) => acc + v.monto, 0);

        el.innerHTML = `
          <article class="card">
            <div class="card-header">
              <div>
                <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.vencimientos)}</h2>
                <span class="card-subtitle">
                  Pendiente (${escapeHtml(formatearMesLegible(mes))}): <strong class="monto">${escapeHtml(formatearMoneda(totalPend))}</strong> / ${escapeHtml(formatearMoneda(totalMes))}
                </span>
              </div>
              <button type="button" class="btn btn-primary btn-sm btn-venc-toggle">${formVisible ? "Cerrar" : "+ Agregar"}</button>
            </div>

            ${
              formVisible
                ? `
              <form class="form-grid form-venc-add" style="margin-bottom:12px;">
                <div class="form-field full">
                  <input type="text" class="input inp-v-titulo" maxlength="100" placeholder="Ej. Alquiler, Internet, Tarjeta..." required>
                </div>
                <div class="form-field">
                  <input type="number" class="input inp-v-dia" min="1" max="31" placeholder="Día (1-31)" required>
                </div>
                <div class="form-field">
                  <input type="number" class="input inp-v-monto" min="0" step="0.01" placeholder="Monto estimado" required>
                </div>
                <div class="form-field full form-actions" style="margin-top:0;">
                  <button type="submit" class="btn btn-primary btn-sm">Guardar vencimiento</button>
                </div>
              </form>
            `
                : ""
            }

            ${
              ordenados.length === 0
                ? `<div class="empty-state" style="padding:14px 8px;">Sin vencimientos cargados. Tocá "+ Agregar" para agendar pagos fijos.</div>`
                : `
              <div class="stack-list">
                ${ordenados
                  .map((v) => {
                    const pagado = v.meses_pagados.includes(mes);
                    let badge = `<span class="badge badge-neutral">Pendiente</span>`;
                    if (pagado) {
                      badge = `<span class="badge badge-ingreso">Pagado</span>`;
                    } else if (esMesActual && hoy.getDate() > v.dia_mes) {
                      badge = `<span class="badge badge-egreso">Vencido</span>`;
                    } else if (esMesActual && v.dia_mes - hoy.getDate() <= 5) {
                      badge = `<span class="badge badge-alerta">Vence pronto</span>`;
                    }
                    return `
                      <div class="list-item">
                        <label class="checklist-label">
                          <input type="checkbox" data-venc-id="${escapeHtml(v.id)}" ${pagado ? "checked" : ""}>
                          <div style="min-width:0;">
                            <strong style="${pagado ? "text-decoration:line-through;color:var(--text-muted);" : ""}">Día ${v.dia_mes} · ${escapeHtml(v.titulo)}</strong>
                            <div class="card-subtitle monto">${escapeHtml(formatearMoneda(v.monto))}</div>
                          </div>
                        </label>
                        <div class="row-actions" style="align-items:center;">
                          ${badge}
                          <button type="button" class="btn btn-ghost btn-sm" data-del-venc="${escapeHtml(v.id)}" title="Eliminar">${ICONS.close}</button>
                        </div>
                      </div>
                    `;
                  })
                  .join("")}
              </div>
            `
            }
          </article>
        `;

        el.querySelector(".btn-venc-toggle")?.addEventListener("click", () => {
          formVisible = !formVisible;
          pintar();
        });

        el.querySelector(".form-venc-add")?.addEventListener("submit", (e) => {
          e.preventDefault();
          if (lista.length >= 40) {
            ctx.toast("Máximo 40 vencimientos.", "warn");
            return;
          }
          const titulo = el.querySelector(".inp-v-titulo").value.trim();
          const dia = Math.min(31, Math.max(1, Number(el.querySelector(".inp-v-dia").value || 1)));
          const monto = Math.max(0, Number(el.querySelector(".inp-v-monto").value || 0));
          if (!titulo) return;
          lista.push({
            id: `v_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
            titulo,
            dia_mes: dia,
            monto,
            meses_pagados: [],
          });
          formVisible = false;
          guardar();
          pintar();
        });

        el.querySelectorAll("input[data-venc-id]").forEach((chk) => {
          chk.addEventListener("change", () => {
            const v = lista.find((x) => x.id === chk.dataset.vencId);
            if (!v) return;
            if (chk.checked) {
              if (!v.meses_pagados.includes(mes)) v.meses_pagados.push(mes);
            } else {
              v.meses_pagados = v.meses_pagados.filter((m) => m !== mes);
            }
            guardar();
            pintar();
          });
        });

        el.querySelectorAll("button[data-del-venc]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const idx = lista.findIndex((x) => x.id === btn.dataset.delVenc);
            if (idx >= 0) {
              lista.splice(idx, 1);
              guardar();
              pintar();
            }
          });
        });
      };

      pintar();
    },
  },

  ritmo_gasto: {
    tipo: "ritmo_gasto",
    titulo: "Ritmo de Gasto Diario",
    descripcion: "Promedio diario de gasto en el mes y proyección estimada al cierre del período.",
    icono: "",
    categoria: "metricas",
    varianteCard: "kpi",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { dash, widget }) => {
      const flujo = dash.flujo_mensual;
      const egr = Number(flujo.egresos_totales || 0);
      const ing = Number(flujo.ingresos_totales || 0);
      const [anioStr, mesStr] = String(dash.mes_anio || "2026-01").split("-");
      const anio = Number(anioStr);
      const mesNum = Number(mesStr);
      const diasDelMes = new Date(anio, mesNum, 0).getDate();
      const hoy = new Date();
      const mesHoyKey = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}`;

      let diasTranscurridos = diasDelMes;
      if (dash.mes_anio === mesHoyKey) {
        diasTranscurridos = Math.max(1, hoy.getDate());
      } else if (dash.mes_anio > mesHoyKey) {
        diasTranscurridos = 1;
      }

      const promedioDiario = egr / diasTranscurridos;
      const proyeccion = promedioDiario * diasDelMes;
      const superaIng = ing > 0 && proyeccion > ing;
      const pctVsIng = ing > 0 ? Math.min(100, (proyeccion / ing) * 100) : 0;

      el.innerHTML = `
        <article class="kpi-card">
          <div class="kpi-label">
            <span>${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.ritmo_gasto)}</span>
            <span class="badge ${superaIng ? "badge-egreso" : "badge-neutral"}">Día ${diasTranscurridos}/${diasDelMes}</span>
          </div>
          <div class="kpi-value monto">${escapeHtml(formatearMoneda(promedioDiario))}<span style="font-size:13px;font-weight:500;color:var(--text-secondary);"> / día</span></div>
          ${
            ing > 0
              ? `
            <div class="progress-track" style="height:6px;">
              <div class="progress-fill ${superaIng ? "progress-danger" : "progress-ok"}" style="width:${pctVsIng}%"></div>
            </div>
          `
              : ""
          }
          <div class="kpi-meta" style="justify-content:space-between;">
            <span>Proyección cierre: <strong class="monto ${superaIng ? "text-egreso" : ""}">${escapeHtml(formatearMoneda(proyeccion))}</strong></span>
          </div>
        </article>
      `;
    },
  },

  top_gastos: {
    tipo: "top_gastos",
    titulo: "Top 5 Gastos del Mes",
    descripcion: "Ranking de los 5 egresos individuales más altos del mes seleccionado.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: async (_w, ctx) => obtenerTransaccionesMesCompartidas(ctx.state.mesSeleccionado),
    render: (el, { dash, extraData, widget, ctx }) => {
      const categoriasMap = new Map(ctx.state.categorias.map((c) => [c.id, c.nombre]));
      const totalEgr = Number(dash.flujo_mensual?.egresos_totales || 0);
      const top = (Array.isArray(extraData) ? extraData : [])
        .filter((tx) => tx.tipo === "EGRESO")
        .sort((a, b) => Number(b.monto) - Number(a.monto))
        .slice(0, 5);

      el.innerHTML = `
        <article class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.top_gastos)}</h2>
              <span class="card-subtitle">${escapeHtml(formatearMesLegible(dash.mes_anio))}</span>
            </div>
            <a href="#movimientos" class="btn btn-ghost btn-sm">Movimientos →</a>
          </div>
          ${
            top.length === 0
              ? `<div class="empty-state">Sin egresos registrados en este mes.</div>`
              : `
            <div class="stack-list">
              ${top
                .map((tx, idx) => {
                  const pct = totalEgr > 0 ? (Number(tx.monto) / totalEgr) * 100 : 0;
                  const catNom = categoriasMap.get(tx.categoria_id) || `#${tx.categoria_id}`;
                  return `
                    <div class="list-item">
                      <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                        <span class="badge badge-neutral">#${idx + 1}</span>
                        <div style="min-width:0;">
                          <strong style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(tx.motivo)}</strong>
                          <div class="card-subtitle">${escapeHtml(catNom)} · ${escapeHtml(formatearPorcentaje(pct))} del gasto</div>
                        </div>
                      </div>
                      <strong class="monto text-egreso">-${escapeHtml(formatearMoneda(tx.monto))}</strong>
                    </div>
                  `;
                })
                .join("")}
            </div>
          `
          }
        </article>
      `;
    },
  },

  calculadora: {
    tipo: "calculadora",
    titulo: "Calculadora Rápida",
    descripcion: "Calculadora aritmética integrada en la pizarra con copia rápida del resultado.",
    icono: "",
    categoria: "utilidades",
    varianteCard: "panel",
    tamanosPermitidos: ["sm", "md", "lg", "full"],
    tamanoDefecto: "sm",
    unico: false,
    configDefecto: {},
    cargarDatos: null,
    render: (el, { widget, ctx }) => {
      let expr = "0";
      let recienCalculado = false;

      const teclas = [
        { lbl: "C", act: "clear", cls: "is-op" },
        { lbl: "⌫", act: "back", cls: "is-op" },
        { lbl: "%", val: "%", cls: "is-op" },
        { lbl: "÷", val: "/", cls: "is-op" },
        { lbl: "7", val: "7" },
        { lbl: "8", val: "8" },
        { lbl: "9", val: "9" },
        { lbl: "×", val: "*", cls: "is-op" },
        { lbl: "4", val: "4" },
        { lbl: "5", val: "5" },
        { lbl: "6", val: "6" },
        { lbl: "-", val: "-", cls: "is-op" },
        { lbl: "1", val: "1" },
        { lbl: "2", val: "2" },
        { lbl: "3", val: "3" },
        { lbl: "+", val: "+", cls: "is-op" },
        { lbl: "0", val: "0" },
        { lbl: "00", val: "00" },
        { lbl: ".", val: "." },
        { lbl: "=", act: "eq", cls: "is-eq" },
      ];

      el.innerHTML = `
        <article class="card">
          <div class="card-header" style="margin-bottom:10px;">
            <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.calculadora)}</h2>
            <button type="button" class="btn btn-ghost btn-sm btn-calc-copy" title="Copiar valor">${ICONS.copy}</button>
          </div>
          <div class="calc-display tabular">0</div>
          <div class="calc-grid">
            ${teclas
              .map(
                (t) =>
                  `<button type="button" class="calc-btn ${t.cls || ""}" ${
                    t.act ? `data-act="${t.act}"` : `data-val="${t.val}"`
                  }>${escapeHtml(t.lbl)}</button>`
              )
              .join("")}
          </div>
        </article>
      `;

      const display = el.querySelector(".calc-display");
      const actualizarDisplay = () => {
        display.textContent = expr.replace(/\*/g, "×").replace(/\//g, "÷");
      };

      el.querySelector(".btn-calc-copy")?.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(expr);
          ctx.toast(`Copiado: ${expr}`, "info");
        } catch {
          ctx.toast("No se pudo copiar al portapapeles.", "warn");
        }
      });

      el.querySelectorAll(".calc-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const act = btn.dataset.act;
          const val = btn.dataset.val;
          if (act === "clear") {
            expr = "0";
            recienCalculado = false;
            actualizarDisplay();
            return;
          }
          if (act === "back") {
            expr = expr.length > 1 ? expr.slice(0, -1) : "0";
            recienCalculado = false;
            actualizarDisplay();
            return;
          }
          if (act === "eq") {
            try {
              const res = evaluarExpresionAritmetica(expr);
              expr = String(res);
              recienCalculado = true;
            } catch {
              expr = "Error";
              recienCalculado = true;
            }
            actualizarDisplay();
            return;
          }
          if (val !== undefined) {
            const esDigito = /^[0-9.]$/.test(val) || val === "00";
            if (expr === "Error" || (recienCalculado && esDigito)) {
              expr = val === "." ? "0." : val;
            } else if (expr === "0" && esDigito && val !== ".") {
              expr = val === "00" ? "0" : val;
            } else {
              expr += val;
            }
            recienCalculado = false;
            actualizarDisplay();
          }
        });
      });
    },
  },

  calendario_actividad: {
    tipo: "calendario_actividad",
    titulo: "Calendario de Actividad",
    descripcion: "Almanaque mensual que resalta los días con ingresos, gastos y el detalle diario.",
    icono: "",
    categoria: "seguimiento",
    varianteCard: "panel",
    tamanosPermitidos: ["md", "lg", "xl", "full"],
    tamanoDefecto: "md",
    unico: true,
    configDefecto: {},
    cargarDatos: async (_w, ctx) => obtenerTransaccionesMesCompartidas(ctx.state.mesSeleccionado),
    render: (el, { dash, extraData, widget }) => {
      const [anioStr, mesStr] = String(dash.mes_anio || "2026-01").split("-");
      const anio = Number(anioStr);
      const mesNum = Number(mesStr);
      const diasMes = new Date(anio, mesNum, 0).getDate();
      const primerDiaJs = new Date(anio, mesNum - 1, 1).getDay(); // 0=Dom .. 6=Sab
      const offsetLun = (primerDiaJs + 6) % 7;

      const hoy = new Date();
      const esMesHoy = hoy.getFullYear() === anio && hoy.getMonth() + 1 === mesNum;
      const diaHoy = esMesHoy ? hoy.getDate() : -1;

      const porDia = new Map();
      for (const tx of Array.isArray(extraData) ? extraData : []) {
        const d = new Date(tx.fecha);
        if (d.getFullYear() !== anio || d.getMonth() + 1 !== mesNum) continue;
        const dia = d.getDate();
        const curr = porDia.get(dia) || { ing: 0, egr: 0, cant: 0 };
        if (tx.tipo === "INGRESO") curr.ing += Number(tx.monto || 0);
        else curr.egr += Number(tx.monto || 0);
        curr.cant += 1;
        porDia.set(dia, curr);
      }

      let diaSel = diaHoy > 0 ? diaHoy : 1;

      const pintar = () => {
        const celdas = [];
        for (let i = 0; i < offsetLun; i++) {
          celdas.push(`<div class="calendar-day is-empty" aria-hidden="true"></div>`);
        }
        for (let d = 1; d <= diasMes; d++) {
          const info = porDia.get(d);
          const cls = [
            "calendar-day",
            d === diaHoy ? "is-today" : "",
            d === diaSel ? "is-selected" : "",
          ]
            .filter(Boolean)
            .join(" ");
          celdas.push(`
            <button type="button" class="${cls}" data-cal-day="${d}">
              <span>${d}</span>
              <span class="calendar-dots">
                ${info?.ing > 0 ? `<span class="calendar-dot-ing" title="Ingresos"></span>` : ""}
                ${info?.egr > 0 ? `<span class="calendar-dot-egr" title="Egresos"></span>` : ""}
              </span>
            </button>
          `);
        }

        const det = porDia.get(diaSel) || { ing: 0, egr: 0, cant: 0 };
        el.innerHTML = `
          <article class="card">
            <div class="card-header" style="margin-bottom:10px;">
              <div>
                <h2 class="card-title">${renderTituloWidgetHtml(widget, CATALOGO_WIDGETS.calendario_actividad)}</h2>
                <span class="card-subtitle">${escapeHtml(formatearMesLegible(dash.mes_anio))}</span>
              </div>
              <span class="badge badge-neutral">Día ${diaSel}</span>
            </div>
            <div class="calendar-grid">
              ${["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]
                .map((s) => `<div class="calendar-weekday">${s}</div>`)
                .join("")}
              ${celdas.join("")}
            </div>
            <div class="list-item" style="margin-top:10px;">
              <span class="card-subtitle">${det.cant} mov. el día ${diaSel}</span>
              <div style="display:inline-flex;gap:10px;font-size:12px;">
                <span class="monto text-ingreso">+${escapeHtml(formatearMoneda(det.ing))}</span>
                <span class="monto text-egreso">-${escapeHtml(formatearMoneda(det.egr))}</span>
              </div>
            </div>
          </article>
        `;

        el.querySelectorAll("button[data-cal-day]").forEach((btn) => {
          btn.addEventListener("click", () => {
            diaSel = Number(btn.dataset.calDay);
            pintar();
          });
        });
      };

      pintar();
    },
  },
};

export const TABLERO_DEFECTO = {
  compacto: true,
  widgets: [
    { id: "w_kpi_patrimonio", tipo: "kpi_patrimonio", ancho: "sm", config: {} },
    { id: "w_kpi_ingresos", tipo: "kpi_ingresos", ancho: "sm", config: {} },
    { id: "w_kpi_egresos", tipo: "kpi_egresos", ancho: "sm", config: {} },
    { id: "w_kpi_balance", tipo: "kpi_balance", ancho: "sm", config: {} },
    { id: "w_grafico_evolucion", tipo: "grafico_evolucion", ancho: "xl", config: { meses: 6 } },
    { id: "w_grafico_categorias", tipo: "grafico_categorias", ancho: "md", config: { tipo: "EGRESO" } },
    { id: "w_lista_cuentas", tipo: "lista_cuentas", ancho: "md", config: {} },
    { id: "w_presupuestos_mes", tipo: "presupuestos_mes", ancho: "md", config: {} },
    { id: "w_ultimos_movimientos", tipo: "ultimos_movimientos", ancho: "md", config: {} },
  ],
};

function clonarConfigWidget(cfg) {
  const out = {};
  for (const [k, v] of Object.entries(cfg || {})) {
    if (Array.isArray(v)) {
      out[k] = v.map((item) =>
        item && typeof item === "object"
          ? {
              ...item,
              ...(Array.isArray(item.meses_pagados)
                ? { meses_pagados: [...item.meses_pagados] }
                : {}),
            }
          : item
      );
    } else {
      out[k] = v;
    }
  }
  return out;
}

export function clonarTablero(tablero) {
  return {
    compacto: Boolean(tablero?.compacto ?? true),
    widgets: (tablero?.widgets || []).map((w) => ({
      id: w.id,
      tipo: w.tipo,
      ancho: w.ancho,
      config: clonarConfigWidget(w.config),
    })),
  };
}

export function normalizarTableroCliente(rawDashboard) {
  if (!rawDashboard || !Array.isArray(rawDashboard.widgets)) {
    return clonarTablero(TABLERO_DEFECTO);
  }
  const tamanosValidos = new Set(Object.keys(TAMANOS_WIDGET));
  return {
    compacto: rawDashboard.compacto !== false,
    widgets: rawDashboard.widgets
      .filter((w) => w && typeof w.id === "string" && typeof w.tipo === "string")
      .map((w) => ({
        id: w.id,
        tipo: w.tipo,
        ancho: tamanosValidos.has(w.ancho) ? w.ancho : "md",
        config: w.config && typeof w.config === "object" ? clonarConfigWidget(w.config) : {},
      })),
  };
}

// static/js/views/dashboard.js
import { api } from "/static/js/api.js";
import {
  CATALOGO_WIDGETS,
  CATEGORIAS_WIDGETS,
  TABLERO_DEFECTO,
  clonarTablero,
  normalizarTableroCliente,
  resolverIconoWidget,
  resolverTituloWidget,
} from "/static/js/dashboard_widgets.js";
import { escapeHtml, formatearMesLegible } from "/static/js/format.js";
import { ICONS } from "/static/js/icons.js";

const WIDGET_ICONOS_RAPIDOS = [
  "$", "US$", "€", "%", "◈", "◇", "○", "▪", "↗", "↘", "⇄", "∑", "≡", "•", "#",
];

const COLS_POR_ANCHO = { sm: 3, md: 4, lg: 6, xl: 8, full: 12 };

function colsDesdeWidget(widget) {
  const cfgCols = Number(widget?.config?.cols);
  if (Number.isInteger(cfgCols) && cfgCols >= 2 && cfgCols <= 12) {
    return cfgCols;
  }
  return COLS_POR_ANCHO[widget?.ancho] || 4;
}

function anchoDesdeCols(cols) {
  if (cols <= 3) return "sm";
  if (cols <= 4) return "md";
  if (cols <= 6) return "lg";
  if (cols <= 9) return "xl";
  return "full";
}

function minColsParaWidget(def) {
  const permitidos = def?.tamanosPermitidos || ["sm"];
  const mins = permitidos.map((t) => COLS_POR_ANCHO[t] || 3);
  return Math.max(2, Math.min(...mins));
}

function solapanIntervalos(colA, colsA, colB, colsB) {
  return colA < colB + colsB && colB < colA + colsA;
}

function hayColision(widgets, row, col, cols, ignorarId = null) {
  for (const w of widgets) {
    if (w.id === ignorarId) continue;
    const wRow = Number(w.config?.row);
    const wCol = Number(w.config?.col);
    const wCols = colsDesdeWidget(w);
    if (wRow === row && solapanIntervalos(col, cols, wCol, wCols)) {
      return true;
    }
  }
  return false;
}

function primeraCeldaLibre(widgets, cols, desdeRow = 1, ignorarId = null) {
  const maxCols = 12;
  const ancho = Math.min(maxCols, Math.max(2, cols));
  for (let r = Math.max(1, desdeRow); r <= 120; r++) {
    for (let c = 1; c <= maxCols - ancho + 1; c++) {
      if (!hayColision(widgets, r, c, ancho, ignorarId)) {
        return { col: c, row: r };
      }
    }
  }
  return { col: 1, row: 1 };
}

function asegurarPosiciones2D(widgets) {
  let cambio = false;
  const posicionados = [];

  // Conservar primero los que ya tienen coordenadas válidas
  for (const w of widgets) {
    const c = Number(w.config?.col);
    const r = Number(w.config?.row);
    const cols = colsDesdeWidget(w);
    if (
      Number.isInteger(c) &&
      c >= 1 &&
      c + cols - 1 <= 12 &&
      Number.isInteger(r) &&
      r >= 1 &&
      !hayColision(posicionados, r, c, cols, w.id)
    ) {
      w.config = { ...(w.config || {}), col: c, row: r, cols };
      posicionados.push(w);
    }
  }

  // Asignar primer hueco libre a los que no tenían col/row o colisionaban
  for (const w of widgets) {
    if (posicionados.includes(w)) continue;
    const cols = colsDesdeWidget(w);
    const libre = primeraCeldaLibre(posicionados, cols, 1, w.id);
    w.config = { ...(w.config || {}), col: libre.col, row: libre.row, cols };
    posicionados.push(w);
    cambio = true;
  }

  return cambio;
}

function resolverColisionesDesdePrioritario(widgets, idPrioritario) {
  const prio = widgets.find((w) => w.id === idPrioritario);
  if (!prio) return;
  const fijos = [prio];

  for (const w of widgets) {
    if (w.id === idPrioritario) continue;
    const cols = colsDesdeWidget(w);
    let r = Number(w.config?.row) || 1;
    let c = Math.min(13 - cols, Math.max(1, Number(w.config?.col) || 1));

    if (hayColision(fijos, r, c, cols, w.id)) {
      const nueva = primeraCeldaLibre(fijos, cols, r, w.id);
      c = nueva.col;
      r = nueva.row;
    }
    w.config = { ...(w.config || {}), col: c, row: r, cols };
    fijos.push(w);
  }
}

let cacheDashboard = { mes: null, data: null };
let saveTimer = null;

function generarIdWidget(tipo, widgetsExistentes) {
  const usados = new Set(widgetsExistentes.map((w) => w.id));
  const base = `w_${tipo}`.slice(0, 38);
  if (!usados.has(base)) return base;
  let i = 2;
  while (usados.has(`${base}_${i}`)) {
    i++;
  }
  return `${base}_${i}`;
}

export async function renderDashboard(container, ctx, opciones = {}) {
  const { state } = ctx;
  const mes = state.mesSeleccionado;
  const renderId = container.dataset.renderId || "";
  const usarCache = Boolean(opciones.usarCache && cacheDashboard.mes === mes && cacheDashboard.data);

  let dash;
  if (usarCache) {
    dash = cacheDashboard.data;
  } else {
    container.innerHTML = `<div class="loading-box">Cargando resumen financiero de ${escapeHtml(formatearMesLegible(mes))}...</div>`;
    try {
      dash = await api.dashboard({ mes_anio: mes, meses_evolucion: 6, limite_recientes: 6 });
      cacheDashboard = { mes, data: dash };
    } catch (err) {
      if (container.dataset.renderId !== renderId) return;
      container.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message)}</div>`;
      return;
    }
    if (container.dataset.renderId !== renderId) return;
  }

  const tablero = normalizarTableroCliente(state.preferencias?.dashboard);
  asegurarPosiciones2D(tablero.widgets);
  if (state.preferencias?.dashboard) {
    state.preferencias.dashboard = clonarTablero(tablero);
  }
  const editando = Boolean(state.pizarraEditando);

  const sinCuentas = state.cuentas.length === 0;
  const sinCategorias = state.categorias.length === 0;
  const onboardingHtml =
    sinCuentas || sinCategorias
      ? `
      <section class="onboarding-card">
        <div>
          <h2>Primeros pasos en EconomyTracker</h2>
          <p>Para registrar movimientos necesitás al menos una cuenta y una categoría.</p>
        </div>
        <div class="onboarding-actions">
          ${
            sinCuentas
              ? `<button type="button" class="btn btn-primary" id="btn-onb-cuenta">Crear primera cuenta</button>`
              : ""
          }
          ${
            sinCategorias
              ? `<button type="button" class="btn btn-secondary" id="btn-onb-cats">Cargar categorías sugeridas</button>`
              : ""
          }
        </div>
      </section>
    `
      : "";

  const iaDisponible = state.estadoIA && state.estadoIA.disponible === true;

  const guardarTablero = (nuevoTablero, { inmediato = false } = {}) => {
    const limpio = normalizarTableroCliente(nuevoTablero);
    if (state.preferencias) {
      state.preferencias.dashboard = clonarTablero(limpio);
    }
    const enviar = () => {
      ctx.guardarPreferencias({ dashboard: limpio }).catch((err) => {
        ctx.toast(err.message || "No se pudo guardar el diseño de la pizarra.", "error");
      });
    };
    if (saveTimer) {
      clearTimeout(saveTimer);
      saveTimer = null;
    }
    if (inmediato) {
      enviar();
    } else {
      saveTimer = setTimeout(enviar, 250);
    }
  };

  const repintarPizarra = () => renderDashboard(container, ctx, { usarCache: true });

  const abrirCatalogoWidgets = () => {
    const categoriasOrden = Object.keys(CATEGORIAS_WIDGETS);

    const construirHtmlCatalogo = () => {
      const tableroActual = normalizarTableroCliente(state.preferencias?.dashboard);
      const conteoPorTipo = new Map();
      for (const w of tableroActual.widgets) {
        conteoPorTipo.set(w.tipo, (conteoPorTipo.get(w.tipo) || 0) + 1);
      }

      const secciones = categoriasOrden
        .map((catKey) => {
          const defs = Object.values(CATALOGO_WIDGETS).filter((d) => d.categoria === catKey);
          if (defs.length === 0 && catKey !== "mercados") return "";

          if (defs.length === 0) {
            return `
              <div class="catalog-section">
                <h3 class="catalog-section-title">${escapeHtml(CATEGORIAS_WIDGETS[catKey])}</h3>
                <div class="list-item">
                  <div class="card-subtitle">
                    Espacio preparado para conectar widgets de cotizaciones en vivo (dólar oficial, MEP, blue y divisas).
                  </div>
                </div>
              </div>
            `;
          }

          return `
            <div class="catalog-section">
              <h3 class="catalog-section-title">${escapeHtml(CATEGORIAS_WIDGETS[catKey])}</h3>
              <div class="widget-catalog-grid">
                ${defs
                  .map((def) => {
                    const cant = conteoPorTipo.get(def.tipo) || 0;
                    const activoUnico = def.unico && cant > 0;
                    const badgeTxt =
                      cant > 0
                        ? `<span class="badge badge-ingreso">${def.unico ? "En pizarra" : `${cant} en pizarra`}</span>`
                        : "";
                    return `
                      <div class="widget-catalog-item">
                        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;">
                          <div style="display:flex;align-items:center;gap:8px;">
                            ${def.icono ? `<span aria-hidden="true">${escapeHtml(def.icono)}</span>` : ""}
                            <strong>${escapeHtml(def.titulo)}</strong>
                          </div>
                          ${badgeTxt}
                        </div>
                        <p class="card-subtitle" style="margin:0;">${escapeHtml(def.descripcion)}</p>
                        <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:auto;padding-top:6px;">
                          ${
                            cant > 0
                              ? `<button type="button" class="btn btn-danger btn-sm" data-cat-remove="${escapeHtml(def.tipo)}">Quitar</button>`
                              : ""
                          }
                          ${
                            activoUnico
                              ? ""
                              : `<button type="button" class="btn btn-primary btn-sm" data-cat-add="${escapeHtml(def.tipo)}">+ Agregar</button>`
                          }
                        </div>
                      </div>
                    `;
                  })
                  .join("")}
              </div>
            </div>
          `;
        })
        .join("");

      return `
        <div class="stack-list" style="gap:16px;">
          ${secciones}
          <div class="form-actions">
            <button type="button" class="btn btn-primary" id="btn-cerrar-catalogo">Listo</button>
          </div>
        </div>
      `;
    };

    ctx.openModal({
      title: "Catálogo de Widgets",
      html: construirHtmlCatalogo(),
      onMount: (bodyEl) => {
        const enlazar = () => {
          bodyEl.querySelector("#btn-cerrar-catalogo")?.addEventListener("click", ctx.closeModal);

          bodyEl.querySelectorAll("button[data-cat-add]").forEach((btn) => {
            btn.addEventListener("click", () => {
              const tipo = btn.dataset.catAdd;
              const def = CATALOGO_WIDGETS[tipo];
              if (!def) return;
              const t = normalizarTableroCliente(state.preferencias?.dashboard);
              if (t.widgets.length >= 40) {
                ctx.toast("Alcanzaste el máximo de 40 widgets en la pizarra.", "warn");
                return;
              }
              if (def.unico && t.widgets.some((w) => w.tipo === tipo)) {
                return;
              }
              const colsDef = COLS_POR_ANCHO[def.tamanoDefecto || "md"] || 4;
              asegurarPosiciones2D(t.widgets);
              const libre = primeraCeldaLibre(t.widgets, colsDef, 1);
              t.widgets.push({
                id: generarIdWidget(tipo, t.widgets),
                tipo,
                ancho: def.tamanoDefecto || "md",
                config: {
                  ...(def.configDefecto || {}),
                  col: libre.col,
                  row: libre.row,
                  cols: colsDef,
                },
              });
              guardarTablero(t, { inmediato: true });
              repintarPizarra();
              bodyEl.innerHTML = construirHtmlCatalogo();
              enlazar();
            });
          });

          bodyEl.querySelectorAll("button[data-cat-remove]").forEach((btn) => {
            btn.addEventListener("click", () => {
              const tipo = btn.dataset.catRemove;
              const t = normalizarTableroCliente(state.preferencias?.dashboard);
              const idx = t.widgets.findLastIndex((w) => w.tipo === tipo);
              if (idx >= 0) {
                t.widgets.splice(idx, 1);
                guardarTablero(t, { inmediato: true });
                repintarPizarra();
                bodyEl.innerHTML = construirHtmlCatalogo();
                enlazar();
              }
            });
          });
        };

        enlazar();
      },
    });
  };

  container.innerHTML = `
    ${onboardingHtml}

    <div class="view-header board-header">
      <div>
        <span class="card-subtitle">Panorama del período</span>
        <strong>${escapeHtml(formatearMesLegible(dash.mes_anio))}</strong>
        ${
          editando
            ? `<span class="badge badge-accent" style="margin-left:8px;">${tablero.widgets.length} widgets</span>`
            : ""
        }
      </div>
      <div class="onboarding-actions">
        ${
          iaDisponible
            ? `<button type="button" class="btn btn-secondary" id="btn-dash-ia">Analizar mes con IA</button>`
            : ""
        }
        <button type="button" class="btn ${editando ? "btn-primary" : "btn-secondary"}" id="btn-toggle-pizarra">
          ${editando ? "Finalizar edición" : "Personalizar pizarra"}
        </button>
      </div>
    </div>

    ${
      editando
        ? `
      <section class="board-edit-toolbar" aria-label="Herramientas de pizarra">
        <div class="card-subtitle">
          Arrastrá cada tarjeta a cualquier celda libre del tablero o estirá sus bordes para ajustar su tamaño.
        </div>
        <div class="onboarding-actions">
          <button type="button" class="btn btn-primary btn-sm" id="btn-catalogo-widgets">+ Agregar widgets</button>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-compactar-pizarra" title="Reacomoda todo eliminando filas o espacios vacíos">Compactar espacios</button>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-reset-pizarra">Restaurar pizarra</button>
        </div>
      </section>
    `
        : ""
    }

    <section id="widget-board" class="widget-board ${editando ? "is-board-editing" : ""}"></section>
  `;

  container.querySelector("#btn-onb-cuenta")?.addEventListener("click", () => ctx.abrirModalNuevaCuenta());
  container.querySelector("#btn-onb-cats")?.addEventListener("click", () => ctx.cargarCategoriasSugeridas());
  container.querySelector("#btn-dash-ia")?.addEventListener("click", () => ctx.analizarMesDesdeDashboard());

  container.querySelector("#btn-toggle-pizarra")?.addEventListener("click", () => {
    state.pizarraEditando = !state.pizarraEditando;
    repintarPizarra();
  });

  if (editando) {
    container.querySelector("#btn-catalogo-widgets")?.addEventListener("click", abrirCatalogoWidgets);
    container.querySelector("#btn-compactar-pizarra")?.addEventListener("click", () => {
      const t = normalizarTableroCliente(state.preferencias?.dashboard);
      for (const w of t.widgets) {
        if (w.config) {
          delete w.config.col;
          delete w.config.row;
        }
      }
      asegurarPosiciones2D(t.widgets);
      guardarTablero(t, { inmediato: true });
      ctx.toast("Espacios compactados.", "info");
      repintarPizarra();
    });
    container.querySelector("#btn-reset-pizarra")?.addEventListener("click", () => {
      const def = clonarTablero(TABLERO_DEFECTO);
      asegurarPosiciones2D(def.widgets);
      guardarTablero(def, { inmediato: true });
      ctx.toast("Pizarra restaurada al diseño original.", "success");
      repintarPizarra();
    });
  }

  const boardEl = container.querySelector("#widget-board");
  boardEl.addEventListener("et:divisas-refresh", () => repintarPizarra());

  if (tablero.widgets.length === 0) {
    boardEl.innerHTML = `
      <div class="card empty-state board-col-full">
        <p style="margin:0 0 12px;">Tu pizarra está vacía. Agregá los widgets que quieras ver en tu inicio.</p>
        <div class="onboarding-actions" style="justify-content:center;">
          <button type="button" class="btn btn-primary" id="btn-empty-add">+ Agregar widgets</button>
          <button type="button" class="btn btn-secondary" id="btn-empty-reset">↺ Restaurar predeterminados</button>
        </div>
      </div>
    `;
    boardEl.querySelector("#btn-empty-add")?.addEventListener("click", abrirCatalogoWidgets);
    boardEl.querySelector("#btn-empty-reset")?.addEventListener("click", () => {
      guardarTablero(clonarTablero(TABLERO_DEFECTO), { inmediato: true });
      repintarPizarra();
    });
    return;
  }

  const maxRow = tablero.widgets.reduce((mx, w) => Math.max(mx, Number(w.config?.row) || 1), 1);

  tablero.widgets.forEach((widget) => {
    const def = CATALOGO_WIDGETS[widget.tipo];
    const wrapper = document.createElement("div");
    const colsInicial = colsDesdeWidget(widget);
    const colInicial = Math.min(13 - colsInicial, Math.max(1, Number(widget.config?.col) || 1));
    const rowInicial = Math.max(1, Number(widget.config?.row) || 1);
    const altoInicial = Number(widget.config?.alto);

    wrapper.className = `board-widget board-col-${widget.ancho} ${editando ? "is-editing" : ""}`;
    wrapper.dataset.widgetId = widget.id;
    wrapper.style.setProperty("--widget-cols", String(colsInicial));
    wrapper.style.setProperty("--widget-col-start", String(colInicial));
    wrapper.style.setProperty("--widget-row-start", String(rowInicial));
    wrapper.style.setProperty("--widget-cols-md", String(colsInicial <= 4 ? 3 : 6));
    if (Number.isFinite(altoInicial) && altoInicial >= 120) {
      wrapper.style.setProperty("--widget-alto", `${Math.round(altoInicial)}px`);
    }

    const abrirModalPersonalizarWidget = (wItem, wDef) => {
      const iconoOrig = wDef?.icono || "";
      const tituloOrig = wDef?.titulo || wItem.tipo;
      const tieneIconoEfectivo = Boolean(resolverIconoWidget(wItem, wDef));
      const tituloInicial =
        typeof wItem.config?.titulo_custom === "string" ? wItem.config.titulo_custom : "";
      const iconoInicial =
        typeof wItem.config?.icono_custom === "string" && wItem.config.icono_custom.trim() !== ""
          ? wItem.config.icono_custom
          : iconoOrig;

      ctx.openModal({
        title: "Personalizar nombre e icono",
        html: `
          <form id="form-custom-widget" class="form-grid">
            <div class="form-field full">
              <label for="wc-titulo">Nombre del widget (vacío = ${escapeHtml(tituloOrig)})</label>
              <input id="wc-titulo" type="text" maxlength="60" class="input" value="${escapeHtml(tituloInicial)}" placeholder="${escapeHtml(tituloOrig)}">
            </div>

            <label class="switch-row form-field full" style="cursor:pointer;">
              <div>
                <strong>Mostrar símbolo junto al título</strong>
                <div class="card-subtitle">Mantenelo desactivado para un encabezado limpio</div>
              </div>
              <span class="switch">
                <input type="checkbox" id="wc-mostrar-icono" ${tieneIconoEfectivo ? "checked" : ""}>
                <span class="switch-slider"></span>
              </span>
            </label>

            <div class="form-field full" id="wc-icono-wrap">
              <label for="wc-icono">Símbolo</label>
              <input id="wc-icono" type="text" maxlength="8" class="input" value="${escapeHtml(iconoInicial)}" placeholder="Ej. $ o ◈">
              <div class="emoji-picker-grid" style="margin-top:8px;">
                ${WIDGET_ICONOS_RAPIDOS.map(
                  (ico) =>
                    `<button type="button" class="emoji-chip ${iconoInicial === ico ? "active" : ""}" data-wc-ico="${ico}">${ico}</button>`
                ).join("")}
              </div>
            </div>

            <div class="form-field full form-actions" style="justify-content:space-between;">
              <button type="button" class="btn btn-secondary" id="btn-wc-reset">Restaurar original</button>
              <div style="display:inline-flex;gap:8px;">
                <button type="button" class="btn btn-secondary" id="btn-wc-cancel">Cancelar</button>
                <button type="submit" class="btn btn-primary">Guardar</button>
              </div>
            </div>
          </form>
        `,
        onMount: (bodyEl) => {
          const chkMostrar = bodyEl.querySelector("#wc-mostrar-icono");
          const wrapIcono = bodyEl.querySelector("#wc-icono-wrap");
          const inpIcono = bodyEl.querySelector("#wc-icono");
          const syncVis = () => {
            wrapIcono.classList.toggle("hidden", !chkMostrar.checked);
          };
          syncVis();
          chkMostrar.addEventListener("change", syncVis);

          bodyEl.querySelectorAll("button[data-wc-ico]").forEach((b) => {
            b.addEventListener("click", () => {
              inpIcono.value = b.dataset.wcIco || "";
              chkMostrar.checked = true;
              syncVis();
              bodyEl.querySelectorAll("button[data-wc-ico]").forEach((x) => x.classList.remove("active"));
              b.classList.add("active");
            });
          });

          bodyEl.querySelector("#btn-wc-cancel")?.addEventListener("click", ctx.closeModal);
          bodyEl.querySelector("#btn-wc-reset")?.addEventListener("click", () => {
            const t = normalizarTableroCliente(state.preferencias?.dashboard);
            const target = t.widgets.find((x) => x.id === wItem.id);
            if (!target) return;
            const cfg = { ...(target.config || {}) };
            delete cfg.titulo_custom;
            delete cfg.icono_custom;
            delete cfg.mostrar_icono;
            target.config = cfg;
            guardarTablero(t, { inmediato: true });
            ctx.closeModal();
            ctx.toast("Nombre e icono restaurados.", "info");
            repintarPizarra();
          });

          bodyEl.querySelector("#form-custom-widget")?.addEventListener("submit", (e) => {
            e.preventDefault();
            const t = normalizarTableroCliente(state.preferencias?.dashboard);
            const target = t.widgets.find((x) => x.id === wItem.id);
            if (!target) return;
            const cfg = { ...(target.config || {}) };
            const nuevoTitulo = bodyEl.querySelector("#wc-titulo").value.trim();
            const mostrar = chkMostrar.checked;
            const nuevoIcono = inpIcono.value.trim();

            if (nuevoTitulo) cfg.titulo_custom = nuevoTitulo;
            else delete cfg.titulo_custom;

            if (mostrar && nuevoIcono) {
              delete cfg.mostrar_icono;
              if (nuevoIcono !== iconoOrig) {
                cfg.icono_custom = nuevoIcono;
              } else {
                delete cfg.icono_custom;
              }
            } else {
              cfg.mostrar_icono = false;
              delete cfg.icono_custom;
            }

            target.config = cfg;
            guardarTablero(t, { inmediato: true });
            ctx.closeModal();
            ctx.toast("Personalización del widget guardada.", "success");
            repintarPizarra();
          });
        },
      });
    };

    if (editando) {
      const editBar = document.createElement("div");
      editBar.className = "widget-edit-bar";
      const icoBarra = resolverIconoWidget(widget, def);
      const txtBarra = resolverTituloWidget(widget, def, widget.tipo);
      const tituloBarra = icoBarra ? `${icoBarra} ${txtBarra}` : txtBarra;

      editBar.innerHTML = `
        <span class="widget-drag-handle" title="Arrastrá a cualquier lugar del tablero">⋮⋮ ${escapeHtml(tituloBarra)}</span>
        <div class="widget-edit-actions">
          <button type="button" class="btn btn-ghost btn-sm" data-customize="1" title="Cambiar nombre e icono">${ICONS.edit}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-center="1" title="Centrar en su fila">${ICONS.center}</button>
          <button type="button" class="btn btn-danger btn-sm" data-remove="1" title="Quitar de la pizarra">${ICONS.close}</button>
        </div>
      `;

      editBar.querySelector("button[data-customize]")?.addEventListener("click", () => {
        abrirModalPersonalizarWidget(widget, def);
      });

      editBar.querySelector("button[data-center]")?.addEventListener("click", () => {
        const t = normalizarTableroCliente(state.preferencias?.dashboard);
        asegurarPosiciones2D(t.widgets);
        const target = t.widgets.find((w) => w.id === widget.id);
        if (!target) return;
        const wCols = colsDesdeWidget(target);
        const colCentrada = Math.max(1, Math.floor((12 - wCols) / 2) + 1);
        target.config = { ...(target.config || {}), col: colCentrada };
        resolverColisionesDesdePrioritario(t.widgets, target.id);
        guardarTablero(t, { inmediato: true });
        repintarPizarra();
      });

      editBar.querySelector("button[data-remove]")?.addEventListener("click", () => {
        const t = normalizarTableroCliente(state.preferencias?.dashboard);
        t.widgets = t.widgets.filter((w) => w.id !== widget.id);
        guardarTablero(t, { inmediato: true });
        repintarPizarra();
      });

      wrapper.appendChild(editBar);

      // Drag 2D libre a cualquier columna y fila del tablero
      wrapper.addEventListener("pointerdown", (e) => {
        if (e.button !== undefined && e.button !== 0) return;
        if (window.innerWidth <= 1120) return;
        if (e.target.closest("button, a, input, select, textarea, .widget-resize-handle")) return;

        const startX = e.clientX;
        const startY = e.clientY;
        const wrapRect = wrapper.getBoundingClientRect();
        const boardRect = boardEl.getBoundingClientRect();
        const offsetX = startX - wrapRect.left;

        // Medir bandas verticales de las filas actuales antes de mover
        const bandasPorFila = new Map();
        boardEl.querySelectorAll(".board-widget").forEach((el) => {
          const r = Number(el.style.getPropertyValue("--widget-row-start")) || 1;
          const rc = el.getBoundingClientRect();
          const prev = bandasPorFila.get(r);
          if (!prev) {
            bandasPorFila.set(r, { top: rc.top, bottom: rc.bottom });
          } else {
            prev.top = Math.min(prev.top, rc.top);
            prev.bottom = Math.max(prev.bottom, rc.bottom);
          }
        });
        const bandasOrdenadas = Array.from(bandasPorFila.entries()).sort((a, b) => a[0] - b[0]);

        let arrastrando = false;
        let ghost = null;
        let targetCol = colInicial;
        let targetRow = rowInicial;
        const colStep = boardRect.width / 12;

        const calcularDestino = (ev) => {
          const desiredLeft = ev.clientX - boardRect.left - offsetX;
          const c = Math.round(desiredLeft / colStep) + 1;
          targetCol = Math.min(13 - colsInicial, Math.max(1, c));

          // Determinar fila por coordenada vertical
          let filaEncontrada = null;
          if (bandasOrdenadas.length > 0 && bandasOrdenadas[0][0] > 1 && ev.clientY < bandasOrdenadas[0][1].top - 10) {
            filaEncontrada = Math.max(1, bandasOrdenadas[0][0] - 1);
          } else {
            for (const [rNum, b] of bandasOrdenadas) {
              if (ev.clientY <= b.bottom + 8) {
                filaEncontrada = rNum;
                break;
              }
            }
          }
          if (filaEncontrada === null) {
            const ultimaFila = bandasOrdenadas.length > 0 ? bandasOrdenadas[bandasOrdenadas.length - 1][0] : maxRow;
            filaEncontrada = ultimaFila + 1;
          }
          targetRow = Math.max(1, filaEncontrada);
        };

        const onMove = (ev) => {
          if (!arrastrando) {
            if (Math.hypot(ev.clientX - startX, ev.clientY - startY) < 6) return;
            arrastrando = true;
            wrapper.setPointerCapture?.(e.pointerId);
            wrapper.classList.add("is-dragging");
            boardEl.classList.add("is-dragging-any");

            ghost = document.createElement("div");
            ghost.className = "board-drop-ghost";
            boardEl.appendChild(ghost);
          }

          calcularDestino(ev);
          ghost.style.gridColumn = `${targetCol} / span ${colsInicial}`;
          ghost.style.gridRow = `${targetRow}`;
          ghost.textContent = `Col ${targetCol} · Fila ${targetRow}`;
        };

        const onUp = () => {
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          window.removeEventListener("pointercancel", onUp);
          if (!arrastrando) return;

          wrapper.classList.remove("is-dragging");
          boardEl.classList.remove("is-dragging-any");
          ghost?.remove();

          if (targetCol !== colInicial || targetRow !== rowInicial) {
            const t = normalizarTableroCliente(state.preferencias?.dashboard);
            asegurarPosiciones2D(t.widgets);
            const moved = t.widgets.find((w) => w.id === widget.id);
            if (moved) {
              moved.config = {
                ...(moved.config || {}),
                col: targetCol,
                row: targetRow,
                cols: colsInicial,
              };
              resolverColisionesDesdePrioritario(t.widgets, moved.id);
              guardarTablero(t, { inmediato: true });
              repintarPizarra();
            }
          }
        };

        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
      });
    }

    const contentEl = document.createElement("div");
    contentEl.className = "widget-content";
    wrapper.appendChild(contentEl);

    if (editando) {
      const resizeBadge = document.createElement("div");
      resizeBadge.className = "widget-resize-badge hidden";
      wrapper.appendChild(resizeBadge);

      const handleX = document.createElement("div");
      handleX.className = "widget-resize-handle widget-resize-handle-x";
      handleX.title = "Arrastrá el borde derecho para cambiar el ancho";

      const handleY = document.createElement("div");
      handleY.className = "widget-resize-handle widget-resize-handle-y";
      handleY.title = "Arrastrá el borde inferior para cambiar el alto (doble clic: automático)";

      const handleXY = document.createElement("div");
      handleXY.className = "widget-resize-handle widget-resize-handle-xy";
      handleXY.title = "Arrastrá la esquina para ajustar ancho y alto";

      const minCols = minColsParaWidget(def);

      const iniciarResize = (e, modo) => {
        if (e.button !== undefined && e.button !== 0) return;
        e.preventDefault();
        e.stopPropagation();

        const handleEl = e.currentTarget;
        handleEl.setPointerCapture?.(e.pointerId);
        wrapper.classList.add("is-resizing");

        const boardRect = boardEl.getBoundingClientRect();
        const wrapRect = wrapper.getBoundingClientRect();
        const totalCols = window.innerWidth <= 1120 ? 6 : 12;
        const colPx = boardRect.width / totalCols;

        const startX = e.clientX;
        const startY = e.clientY;
        const startWidth = wrapRect.width;
        const startHeight = wrapRect.height;

        let colsActual = colsDesdeWidget(widget);
        const colStartActual = Number(widget.config?.col) || 1;
        const maxColsDesdeAqui = totalCols === 12 ? 13 - colStartActual : 12;
        let altoActual = Number.isFinite(Number(widget.config?.alto))
          ? Number(widget.config.alto)
          : null;

        const actualizarBadge = () => {
          const partes = [`${colsActual} / 12 cols`];
          if (altoActual !== null) partes.push(`${Math.round(altoActual)}px`);
          resizeBadge.textContent = partes.join(" · ");
          resizeBadge.classList.remove("hidden");
        };
        actualizarBadge();

        const onMove = (ev) => {
          if (modo === "x" || modo === "xy") {
            const targetW = startWidth + (ev.clientX - startX);
            if (totalCols === 12) {
              colsActual = Math.min(maxColsDesdeAqui, Math.max(minCols, Math.round(targetW / colPx)));
            } else {
              const span6 = Math.min(6, Math.max(2, Math.round(targetW / colPx)));
              colsActual = Math.min(12, Math.max(minCols, span6 * 2));
            }
            wrapper.style.setProperty("--widget-cols", String(colsActual));
            wrapper.style.setProperty("--widget-cols-md", String(colsActual <= 4 ? 3 : 6));
          }
          if (modo === "y" || modo === "xy") {
            const targetH = Math.min(800, Math.max(120, Math.round(startHeight + (ev.clientY - startY))));
            altoActual = targetH;
            wrapper.style.setProperty("--widget-alto", `${targetH}px`);
          }
          actualizarBadge();
        };

        const finalizar = () => {
          handleEl.removeEventListener("pointermove", onMove);
          handleEl.removeEventListener("pointerup", finalizar);
          handleEl.removeEventListener("pointercancel", finalizar);
          wrapper.classList.remove("is-resizing");
          resizeBadge.classList.add("hidden");

          const t = normalizarTableroCliente(state.preferencias?.dashboard);
          asegurarPosiciones2D(t.widgets);
          const target = t.widgets.find((w) => w.id === widget.id);
          if (!target) return;
          target.ancho = anchoDesdeCols(colsActual);
          target.config = { ...(target.config || {}), cols: colsActual };
          if (altoActual !== null) {
            target.config.alto = Math.round(altoActual);
          }
          resolverColisionesDesdePrioritario(t.widgets, target.id);
          guardarTablero(t, { inmediato: true });
          repintarPizarra();
        };

        handleEl.addEventListener("pointermove", onMove);
        handleEl.addEventListener("pointerup", finalizar);
        handleEl.addEventListener("pointercancel", finalizar);
      };

      handleX.addEventListener("pointerdown", (e) => iniciarResize(e, "x"));
      handleY.addEventListener("pointerdown", (e) => iniciarResize(e, "y"));
      handleXY.addEventListener("pointerdown", (e) => iniciarResize(e, "xy"));

      handleY.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        wrapper.style.removeProperty("--widget-alto");
        const t = normalizarTableroCliente(state.preferencias?.dashboard);
        const target = t.widgets.find((w) => w.id === widget.id);
        if (!target) return;
        const cfg = { ...(target.config || {}) };
        delete cfg.alto;
        target.config = cfg;
        widget.config = { ...cfg };
        guardarTablero(t, { inmediato: true });
        ctx.toast("Alto automático restaurado.", "info");
      });

      wrapper.appendChild(handleX);
      wrapper.appendChild(handleY);
      wrapper.appendChild(handleXY);
    }

    boardEl.appendChild(wrapper);

    if (!def) {
      contentEl.innerHTML = `
        <article class="card empty-state">
          Widget no disponible (<code>${escapeHtml(widget.tipo)}</code>).
        </article>
      `;
      return;
    }

    const onUpdateConfig = (parcial) => {
      const t = normalizarTableroCliente(state.preferencias?.dashboard);
      const target = t.widgets.find((w) => w.id === widget.id);
      if (!target) return;
      target.config = { ...(target.config || {}), ...parcial };
      guardarTablero(t);
    };

    const montarWidget = async () => {
      if (typeof def.cargarDatos === "function") {
        contentEl.innerHTML = `<article class="card loading-box">Cargando ${escapeHtml(def.titulo)}...</article>`;
        try {
          const extraData = await def.cargarDatos(widget, ctx, dash);
          if (!contentEl.isConnected || container.dataset.renderId !== renderId) return;
          def.render(contentEl, { dash, extraData, widget, ctx, onUpdateConfig });
        } catch (err) {
          if (!contentEl.isConnected || container.dataset.renderId !== renderId) return;
          contentEl.innerHTML = `
            <article class="card empty-state">
              <div class="text-egreso" style="margin-bottom:8px;">${escapeHtml(err.message || "Error al cargar el widget.")}</div>
              <button type="button" class="btn btn-secondary btn-sm btn-retry-widget">↻ Reintentar</button>
            </article>
          `;
          contentEl.querySelector(".btn-retry-widget")?.addEventListener("click", montarWidget);
        }
      } else {
        def.render(contentEl, { dash, extraData: null, widget, ctx, onUpdateConfig });
      }
    };

    montarWidget();
  });
}

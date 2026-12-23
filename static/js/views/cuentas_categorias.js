// static/js/views/cuentas_categorias.js
import { api } from "/static/js/api.js";
import { colorPorIndice, renderGraficoDona } from "/static/js/charts.js";
import {
  escapeHtml,
  etiquetaReferenciaCotizacion,
  formatearMoneda,
  formatearMonedaCorta,
  formatearMontoCuenta,
  formatearPorcentaje,
} from "/static/js/format.js";
import { ICONS } from "/static/js/icons.js";

const cuentasVistasEnArs = new Set();
let verTodasEnArs = false;

export async function renderCuentasCategorias(container, ctx) {
  const { state } = ctx;
  let pat = {
    patrimonio_total: "0.00",
    cantidad_cuentas: 0,
    cantidad_cuentas_incluidas: 0,
    cantidad_cuentas_excluidas: 0,
    total_excluido_ars: "0.00",
    cotizacion_pendiente: false,
    cuentas: [],
    por_tipo: [],
  };

  try {
    pat = await api.patrimonio();
  } catch (err) {
    ctx.toast(err.message, "error");
  }

  const hayExtranjeras = pat.cuentas.some((c) => (c.moneda || "ARS") !== "ARS");

  const renderListaCuentas = () => {
    const listaEl = container.querySelector("#lista-cuentas-patrimonio");
    if (!listaEl) return;

    if (pat.cuentas.length === 0) {
      listaEl.innerHTML = `<div class="empty-state">Todavía no creaste cuentas. Creá la primera para empezar.</div>`;
      return;
    }

    listaEl.innerHTML = pat.cuentas
      .map((c) => {
        const moneda = (c.moneda || "ARS").toUpperCase();
        const esExtranjera = moneda !== "ARS";
        const excluida = c.incluir_en_patrimonio === false;
        const mostrarEnArs = esExtranjera && (verTodasEnArs || cuentasVistasEnArs.has(c.id));
        const tieneEqArs = c.saldo_equivalente_ars !== null && c.saldo_equivalente_ars !== undefined;
        const refLabel = etiquetaReferenciaCotizacion(moneda, c.referencia_cotizacion);

        let saldoHtml = `<strong class="monto">${escapeHtml(formatearMontoCuenta(c.saldo_actual, moneda))}</strong>`;
        let metaFxHtml = "";
        if (mostrarEnArs) {
          if (tieneEqArs) {
            saldoHtml = `<strong class="monto">≈ ${escapeHtml(formatearMontoCuenta(c.saldo_equivalente_ars, "ARS"))}</strong>`;
            metaFxHtml = `<div class="card-subtitle">Original: ${escapeHtml(formatearMontoCuenta(c.saldo_actual, moneda))} · 1 ${escapeHtml(moneda)} = ${escapeHtml(formatearMontoCuenta(c.tasa_ars, "ARS"))}</div>`;
          } else {
            saldoHtml = `<strong class="monto">${escapeHtml(formatearMontoCuenta(c.saldo_actual, moneda))}</strong>`;
            metaFxHtml = `<div class="card-subtitle">Sin cotización ARS guardada</div>`;
          }
        }

        const badgeMoneda = esExtranjera
          ? `<span class="account-currency-pill">${escapeHtml(moneda)} · ${escapeHtml(refLabel)}</span>`
          : "";
        const badgeExcluida = excluida
          ? `<span class="account-excluded-badge">Excluida del total</span>`
          : "";

        return `
          <div class="list-item account-item ${excluida ? "is-excluded" : ""}">
            <div style="min-width:0;">
              <div class="account-name-row">
                <strong>${escapeHtml(c.nombre)}</strong>
                ${badgeMoneda}
                ${badgeExcluida}
              </div>
              <div class="card-subtitle">
                ${escapeHtml(c.tipo)}${excluida ? "" : ` · ${escapeHtml(formatearPorcentaje(c.porcentaje_total))} del total`}
              </div>
              ${metaFxHtml}
            </div>
            <div class="account-item-right">
              ${saldoHtml}
              <div class="row-actions">
                ${
                  esExtranjera
                    ? `<button type="button" class="btn btn-ghost btn-sm btn-ars-toggle ${mostrarEnArs ? "is-active" : ""}" data-toggle-ars="${c.id}" title="Alternar vista en pesos argentinos">
                        ${ICONS.exchange}
                        <span>${mostrarEnArs ? `Ver en ${escapeHtml(moneda)}` : "Ver en ARS"}</span>
                      </button>`
                    : ""
                }
                <button type="button" class="btn btn-secondary btn-sm" data-edit-cta="${c.id}">Editar</button>
                <button type="button" class="btn btn-danger btn-sm" data-del-cta="${c.id}">Eliminar</button>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    listaEl.querySelectorAll("[data-toggle-ars]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.dataset.toggleArs);
        const cta = pat.cuentas.find((c) => c.id === id);
        if (!cta) return;
        const estabaActiva = verTodasEnArs || cuentasVistasEnArs.has(id);
        if (verTodasEnArs) {
          verTodasEnArs = false;
          pat.cuentas
            .filter((c) => (c.moneda || "ARS") !== "ARS" && c.id !== id)
            .forEach((c) => cuentasVistasEnArs.add(c.id));
          cuentasVistasEnArs.delete(id);
          actualizarBtnTodasArs();
        } else if (estabaActiva) {
          cuentasVistasEnArs.delete(id);
        } else {
          cuentasVistasEnArs.add(id);
          if (cta.saldo_equivalente_ars === null || cta.saldo_equivalente_ars === undefined) {
            await refrescarCotizacionesPatrimonio();
          }
        }
        renderListaCuentas();
      });
    });

    listaEl.querySelectorAll("[data-edit-cta]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.editCta);
        const cta = pat.cuentas.find((c) => c.id === id) || state.cuentas.find((c) => c.id === id);
        if (!cta) return;
        ctx.abrirModalEditarCuenta(cta);
      });
    });

    listaEl.querySelectorAll("[data-del-cta]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.delCta);
        const cta = pat.cuentas.find((c) => c.id === id) || state.cuentas.find((c) => c.id === id);
        if (!cta) return;
        ctx.openModal({
          title: `Eliminar Cuenta`,
          html: `
            <p>¿Confirmás eliminar la cuenta <strong>${escapeHtml(cta.nombre)}</strong>?</p>
            <p class="card-subtitle">Si la cuenta tiene transacciones o transferencias registradas, el sistema impedirá borrarla para proteger el historial.</p>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" id="btn-cancel-dc">Cancelar</button>
              <button type="button" class="btn btn-danger" id="btn-confirm-dc">Eliminar</button>
            </div>
          `,
          onMount: (bodyEl) => {
            bodyEl.querySelector("#btn-cancel-dc").addEventListener("click", ctx.closeModal);
            bodyEl.querySelector("#btn-confirm-dc").addEventListener("click", async () => {
              try {
                await api.eliminarCuenta(cta.id);
                ctx.closeModal();
                ctx.toast("Cuenta eliminada.", "success");
                await ctx.refreshAll();
              } catch (err) {
                ctx.toast(err.message, "error");
              }
            });
          },
        });
      });
    });
  };

  const refrescarCotizacionesPatrimonio = async () => {
    try {
      pat = await api.patrimonio({ forzar_cotizacion: true });
      const subPat = container.querySelector("#cuentas-patrimonio-sub");
      if (subPat) {
        subPat.innerHTML = construirSubtituloPatrimonio(pat);
      }
    } catch {
      ctx.toast("No se pudo actualizar la cotización ARS ahora.", "warn");
    }
  };

  const construirSubtituloPatrimonio = (p) => {
    const exc = Number(p.cantidad_cuentas_excluidas || 0);
    const notaExc = exc > 0 ? ` · ${exc} ${exc === 1 ? "excluida" : "excluidas"} del total` : "";
    const notaPend = p.cotizacion_pendiente ? ` · cotización ARS pendiente` : "";
    return `Patrimonio total: <strong class="monto">${escapeHtml(formatearMoneda(p.patrimonio_total))}</strong>${escapeHtml(notaExc)}${escapeHtml(notaPend)}`;
  };

  const actualizarBtnTodasArs = () => {
    const btn = container.querySelector("#btn-ver-todas-ars");
    if (!btn) return;
    btn.classList.toggle("is-active", verTodasEnArs);
    const span = btn.querySelector("span");
    if (span) span.textContent = verTodasEnArs ? "Moneda original" : "Ver todas en ARS";
  };

  container.innerHTML = `
    <div class="grid-2">
      <!-- Sección Cuentas -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Cuentas</h2>
            <span class="card-subtitle" id="cuentas-patrimonio-sub">${construirSubtituloPatrimonio(pat)}</span>
          </div>
          <div class="row-actions">
            ${
              hayExtranjeras
                ? `<button type="button" class="btn btn-secondary btn-sm btn-ars-toggle ${verTodasEnArs ? "is-active" : ""}" id="btn-ver-todas-ars">
                    ${ICONS.exchange}
                    <span>${verTodasEnArs ? "Moneda original" : "Ver todas en ARS"}</span>
                  </button>`
                : ""
            }
            <button type="button" class="btn btn-primary btn-sm" id="btn-nueva-cuenta">+ Nueva Cuenta</button>
          </div>
        </div>

        <div id="patrimonio-tipo-chart" style="margin-bottom:16px;"></div>

        <div id="lista-cuentas-patrimonio" class="stack-list"></div>
      </section>

      <!-- Sección Categorías -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Categorías</h2>
            <span class="card-subtitle">${state.categorias.length} registradas</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-cat-sugeridas">Cargar sugeridas</button>
        </div>

        <form id="form-alta-categoria" class="inline-add-form">
          <input type="text" id="input-nueva-cat" class="input" maxlength="100" placeholder="Nueva categoría (ej. Gimnasio)" required>
          <button type="submit" class="btn btn-primary">Agregar</button>
        </form>

        <div class="form-field" style="margin-bottom:12px;">
          <input type="search" id="buscar-cat" class="input" placeholder="Filtrar categorías...">
        </div>

        <div id="lista-categorias" class="stack-list"></div>
      </section>
    </div>
  `;

  // Gráfico dona de patrimonio por tipo (solo cuentas incluidas en patrimonio, en ARS)
  const chartBox = container.querySelector("#patrimonio-tipo-chart");
  renderGraficoDona(
    chartBox,
    pat.por_tipo.map((t, idx) => ({
      etiqueta: `${t.tipo} (${t.cantidad_cuentas})`,
      monto: t.saldo_total,
      porcentaje: t.porcentaje_total,
      color: colorPorIndice(idx),
    })),
    formatearMonedaCorta(pat.patrimonio_total),
    formatearMoneda
  );

  renderListaCuentas();

  container.querySelector("#btn-nueva-cuenta").addEventListener("click", () => ctx.abrirModalNuevaCuenta());
  container.querySelector("#btn-ver-todas-ars")?.addEventListener("click", async () => {
    verTodasEnArs = !verTodasEnArs;
    if (!verTodasEnArs) {
      cuentasVistasEnArs.clear();
    } else if (
      pat.cuentas.some(
        (c) => (c.moneda || "ARS") !== "ARS" && (c.saldo_equivalente_ars === null || c.saldo_equivalente_ars === undefined)
      )
    ) {
      await refrescarCotizacionesPatrimonio();
    }
    actualizarBtnTodasArs();
    renderListaCuentas();
  });

  // Categorías
  const listaCatsEl = container.querySelector("#lista-categorias");
  const buscarCatEl = container.querySelector("#buscar-cat");

  const pintarCategorias = () => {
    const q = (buscarCatEl.value || "").trim().toLowerCase();
    const filtradas = q
      ? state.categorias.filter((c) => c.nombre.toLowerCase().includes(q))
      : state.categorias;

    if (filtradas.length === 0) {
      listaCatsEl.innerHTML = `<div class="empty-state">No hay categorías para mostrar.</div>`;
      return;
    }

    listaCatsEl.innerHTML = filtradas
      .map(
        (cat) => `
        <div class="list-item">
          <strong>${escapeHtml(cat.nombre)}</strong>
          <div class="row-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-edit-cat="${cat.id}">Renombrar</button>
            <button type="button" class="btn btn-danger btn-sm" data-del-cat="${cat.id}">Eliminar</button>
          </div>
        </div>
      `
      )
      .join("");

    listaCatsEl.querySelectorAll("[data-edit-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.editCat);
        const cat = state.categorias.find((c) => c.id === id);
        if (!cat) return;
        ctx.openModal({
          title: `Renombrar Categoría`,
          html: `
            <form id="form-edit-cat" class="form-grid">
              <div class="form-field full">
                <label for="ecat-nombre">Nombre</label>
                <input id="ecat-nombre" type="text" maxlength="100" class="input" value="${escapeHtml(cat.nombre)}" required>
              </div>
              <div class="form-field full form-actions">
                <button type="button" class="btn btn-secondary" id="btn-cancel-ecat">Cancelar</button>
                <button type="submit" class="btn btn-primary">Guardar</button>
              </div>
            </form>
          `,
          onMount: (bodyEl) => {
            bodyEl.querySelector("#btn-cancel-ecat").addEventListener("click", ctx.closeModal);
            bodyEl.querySelector("#form-edit-cat").addEventListener("submit", async (e) => {
              e.preventDefault();
              try {
                await api.actualizarCategoria(cat.id, {
                  nombre: bodyEl.querySelector("#ecat-nombre").value.trim(),
                });
                ctx.closeModal();
                ctx.toast("Categoría renombrada.", "success");
                await ctx.refreshAll();
              } catch (err) {
                ctx.toast(err.message, "error");
              }
            });
          },
        });
      });
    });

    listaCatsEl.querySelectorAll("[data-del-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.delCat);
        const cat = state.categorias.find((c) => c.id === id);
        if (!cat) return;
        ctx.openModal({
          title: `Eliminar Categoría`,
          html: `
            <p>¿Confirmás eliminar <strong>${escapeHtml(cat.nombre)}</strong>?</p>
            <p class="card-subtitle">Si tiene transacciones asociadas se bloqueará la eliminación; si solo tenía presupuestos, estos también se eliminarán.</p>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" id="btn-cancel-dcat">Cancelar</button>
              <button type="button" class="btn btn-danger" id="btn-confirm-dcat">Eliminar</button>
            </div>
          `,
          onMount: (bodyEl) => {
            bodyEl.querySelector("#btn-cancel-dcat").addEventListener("click", ctx.closeModal);
            bodyEl.querySelector("#btn-confirm-dcat").addEventListener("click", async () => {
              try {
                await api.eliminarCategoria(cat.id);
                ctx.closeModal();
                ctx.toast("Categoría eliminada.", "success");
                await ctx.refreshAll();
              } catch (err) {
                ctx.toast(err.message, "error");
              }
            });
          },
        });
      });
    });
  };

  pintarCategorias();
  buscarCatEl.addEventListener("input", pintarCategorias);

  container.querySelector("#btn-cat-sugeridas").addEventListener("click", () => ctx.cargarCategoriasSugeridas());

  container.querySelector("#form-alta-categoria").addEventListener("submit", async (e) => {
    e.preventDefault();
    const inp = container.querySelector("#input-nueva-cat");
    const nombre = inp.value.trim();
    if (!nombre) return;
    try {
      await api.crearCategoria({ nombre });
      inp.value = "";
      ctx.toast(`Categoría "${nombre}" creada.`, "success");
      await ctx.refreshAll();
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });
}

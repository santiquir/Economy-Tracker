// static/js/views/cuentas_categorias.js
import { api } from "/static/js/api.js";
import { colorPorIndice, renderGraficoDona } from "/static/js/charts.js";
import { escapeHtml, formatearMoneda, formatearMonedaCorta, formatearPorcentaje } from "/static/js/format.js";

export async function renderCuentasCategorias(container, ctx) {
  const { state } = ctx;
  let pat = { patrimonio_total: "0.00", cuentas: [], por_tipo: [] };

  try {
    pat = await api.patrimonio();
  } catch (err) {
    ctx.toast(err.message, "error");
  }

  container.innerHTML = `
    <div class="grid-2">
      <!-- Sección Cuentas -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Cuentas</h2>
            <span class="card-subtitle">Patrimonio total: <strong class="monto">${escapeHtml(formatearMoneda(pat.patrimonio_total))}</strong></span>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="btn-nueva-cuenta">+ Nueva Cuenta</button>
        </div>

        <div id="patrimonio-tipo-chart" style="margin-bottom:16px;"></div>

        <div class="stack-list">
          ${
            pat.cuentas.length === 0
              ? `<div class="empty-state">Todavía no creaste cuentas. Creá la primera para empezar.</div>`
              : pat.cuentas
                  .map(
                    (c) => `
                  <div class="list-item account-item">
                    <div>
                      <strong>${escapeHtml(c.nombre)}</strong>
                      <div class="card-subtitle">${escapeHtml(c.tipo)} · ${escapeHtml(formatearPorcentaje(c.porcentaje_total))} del total</div>
                    </div>
                    <div class="account-item-right">
                      <strong class="monto">${escapeHtml(formatearMoneda(c.saldo_actual))}</strong>
                      <div class="row-actions">
                        <button type="button" class="btn btn-secondary btn-sm" data-edit-cta="${c.id}">Editar</button>
                        <button type="button" class="btn btn-danger btn-sm" data-del-cta="${c.id}">Eliminar</button>
                      </div>
                    </div>
                  </div>
                `
                  )
                  .join("")
          }
        </div>
      </section>

      <!-- Sección Categorías -->
      <section class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Categorías</h2>
            <span class="card-subtitle">${state.categorias.length} registradas</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-cat-sugeridas">✦ Cargar sugeridas</button>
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

  // Gráfico dona de patrimonio por tipo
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

  // Botones Cuentas
  container.querySelector("#btn-nueva-cuenta").addEventListener("click", () => ctx.abrirModalNuevaCuenta());

  container.querySelectorAll("[data-edit-cta]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.editCta);
      const cta = state.cuentas.find((c) => c.id === id);
      if (!cta) return;
      ctx.openModal({
        title: `Editar Cuenta: ${cta.nombre}`,
        html: `
          <form id="form-edit-cta" class="form-grid">
            <div class="form-field full">
              <label for="ec-nombre">Nombre</label>
              <input id="ec-nombre" type="text" maxlength="100" class="input" value="${escapeHtml(cta.nombre)}" required>
            </div>
            <div class="form-field full">
              <label for="ec-tipo">Tipo</label>
              <input id="ec-tipo" type="text" maxlength="50" list="tipos-cuenta-list" class="input" value="${escapeHtml(cta.tipo)}" required>
              <datalist id="tipos-cuenta-list">
                <option value="Banco">
                <option value="Billetera Virtual">
                <option value="Efectivo">
                <option value="Inversión">
              </datalist>
            </div>
            <p class="form-field full card-subtitle">Para mantener la trazabilidad contable, el saldo actual (${escapeHtml(formatearMoneda(cta.saldo_actual))}) se modifica registrando transacciones o transferencias.</p>
            <div class="form-field full form-actions">
              <button type="button" class="btn btn-secondary" id="btn-cancel-ec">Cancelar</button>
              <button type="submit" class="btn btn-primary">Guardar</button>
            </div>
          </form>
        `,
        onMount: (bodyEl) => {
          bodyEl.querySelector("#btn-cancel-ec").addEventListener("click", ctx.closeModal);
          bodyEl.querySelector("#form-edit-cta").addEventListener("submit", async (e) => {
            e.preventDefault();
            try {
              await api.actualizarCuenta(cta.id, {
                nombre: bodyEl.querySelector("#ec-nombre").value.trim(),
                tipo: bodyEl.querySelector("#ec-tipo").value.trim(),
              });
              ctx.closeModal();
              ctx.toast("Cuenta actualizada.", "success");
              await ctx.refreshAll();
            } catch (err) {
              ctx.toast(err.message, "error");
            }
          });
        },
      });
    });
  });

  container.querySelectorAll("[data-del-cta]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.delCta);
      const cta = state.cuentas.find((c) => c.id === id);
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

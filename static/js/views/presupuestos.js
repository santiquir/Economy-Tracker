// static/js/views/presupuestos.js
import { api } from "/static/js/api.js";
import {
  desplazarMes,
  escapeHtml,
  formatearMesLegible,
  formatearMoneda,
  formatearPorcentaje,
} from "/static/js/format.js";

export async function renderPresupuestos(container, ctx) {
  const { state } = ctx;
  const mes = state.mesSeleccionado;

  container.innerHTML = `<div class="loading-box">Cargando presupuestos de ${escapeHtml(formatearMesLegible(mes))}...</div>`;

  let resumen = [];
  try {
    resumen = await api.resumenPresupuestos(mes);
  } catch (err) {
    container.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message)}</div>`;
    return;
  }

  const totalLimite = resumen.reduce((acc, p) => acc + Number(p.monto_limite), 0);
  const totalGastado = resumen.reduce((acc, p) => acc + Number(p.monto_gastado), 0);
  const totalDisponible = totalLimite - totalGastado;
  const cantExcedidos = resumen.filter((p) => p.excedido).length;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <span class="card-subtitle">Control mensual</span>
        <strong>${escapeHtml(formatearMesLegible(mes))}</strong>
      </div>
      <div class="onboarding-actions">
        <button type="button" class="btn btn-secondary" id="btn-copiar-mes">⎘ Copiar del mes anterior</button>
        <button type="button" class="btn btn-primary" id="btn-nuevo-presupuesto">+ Nuevo Presupuesto</button>
      </div>
    </div>

    <section class="grid-4">
      <article class="kpi-card">
        <div class="kpi-label"><span>Total Presupuestado</span><span>${resumen.length} cat.</span></div>
        <div class="kpi-value monto">${escapeHtml(formatearMoneda(totalLimite))}</div>
      </article>
      <article class="kpi-card">
        <div class="kpi-label"><span>Gastado</span></div>
        <div class="kpi-value monto text-egreso">${escapeHtml(formatearMoneda(totalGastado))}</div>
      </article>
      <article class="kpi-card">
        <div class="kpi-label"><span>Disponible Neto</span></div>
        <div class="kpi-value monto ${totalDisponible < 0 ? "text-egreso" : "text-ingreso"}">${escapeHtml(formatearMoneda(totalDisponible))}</div>
      </article>
      <article class="kpi-card">
        <div class="kpi-label"><span>Excedidos</span></div>
        <div class="kpi-value monto ${cantExcedidos > 0 ? "text-egreso" : "text-ingreso"}">${cantExcedidos}</div>
      </article>
    </section>

    <section class="grid-2" id="presupuestos-cards">
      ${
        resumen.length === 0
          ? `<div class="card empty-state" style="grid-column:1/-1;">No tenés presupuestos definidos para ${escapeHtml(formatearMesLegible(mes))}. Creá uno o copiá los del mes anterior.</div>`
          : resumen
              .map((p) => {
                const pctReal = Number(p.porcentaje_consumido);
                const pctBarra = Math.min(100, Math.max(0, pctReal));
                const barCls = p.excedido
                  ? "progress-danger"
                  : pctReal >= 80
                  ? "progress-warn"
                  : "progress-ok";
                const estadoBadge = p.excedido
                  ? `<span class="badge badge-egreso">Excedido</span>`
                  : pctReal >= 80
                  ? `<span class="badge badge-alerta">Cerca del límite</span>`
                  : `<span class="badge badge-ingreso">En rango</span>`;

                return `
                  <article class="card">
                    <div class="card-header">
                      <div>
                        <h3 class="card-title">${escapeHtml(p.categoria_nombre)}</h3>
                        <span class="card-subtitle">${escapeHtml(formatearPorcentaje(p.porcentaje_consumido))} consumido</span>
                      </div>
                      ${estadoBadge}
                    </div>
                    <div class="progress-track" style="margin-bottom:12px;">
                      <div class="progress-fill ${barCls}" style="width:${pctBarra}%"></div>
                    </div>
                    <div class="budget-metrics">
                      <div class="budget-metric-item">
                        <span>Gastado</span>
                        <strong class="monto">${escapeHtml(formatearMoneda(p.monto_gastado))}</strong>
                      </div>
                      <div class="budget-metric-item">
                        <span>Límite</span>
                        <strong class="monto">${escapeHtml(formatearMoneda(p.monto_limite))}</strong>
                      </div>
                      <div class="budget-metric-item">
                        <span>Disponible</span>
                        <strong class="monto ${Number(p.monto_disponible) < 0 ? "text-egreso" : "text-ingreso"}">${escapeHtml(formatearMoneda(p.monto_disponible))}</strong>
                      </div>
                    </div>
                    <div class="form-actions" style="margin-top:0;">
                      <button type="button" class="btn btn-secondary btn-sm" data-edit-pres="${p.presupuesto_id}">Editar límite</button>
                      <button type="button" class="btn btn-danger btn-sm" data-del-pres="${p.presupuesto_id}">Eliminar</button>
                    </div>
                  </article>
                `;
              })
              .join("")
      }
    </section>
  `;

  // Nuevo presupuesto
  container.querySelector("#btn-nuevo-presupuesto").addEventListener("click", () => {
    const usadas = new Set(resumen.map((p) => p.categoria_id));
    const disponibles = state.categorias.filter((c) => !usadas.has(c.id));
    if (state.categorias.length === 0) {
      ctx.toast("Primero creá al menos una categoría.", "warn");
      return;
    }
    if (disponibles.length === 0) {
      ctx.toast("Todas tus categorías ya tienen presupuesto en este mes.", "info");
      return;
    }

    const opts = disponibles
      .map((c) => `<option value="${c.id}">${escapeHtml(c.nombre)}</option>`)
      .join("");

    ctx.openModal({
      title: `Nuevo Presupuesto (${formatearMesLegible(mes)})`,
      html: `
        <form id="form-nuevo-pres" class="form-grid">
          <div class="form-field full">
            <label for="np-cat">Categoría</label>
            <select id="np-cat" class="input" required>${opts}</select>
          </div>
          <div class="form-field full">
            <label for="np-limite">Monto límite mensual</label>
            <input id="np-limite" type="number" step="0.01" min="0.01" class="input" placeholder="50000.00" required>
          </div>
          <div class="form-field full form-actions">
            <button type="button" class="btn btn-secondary" id="btn-cancel-np">Cancelar</button>
            <button type="submit" class="btn btn-primary">Crear presupuesto</button>
          </div>
        </form>
      `,
      onMount: (bodyEl) => {
        bodyEl.querySelector("#btn-cancel-np").addEventListener("click", ctx.closeModal);
        bodyEl.querySelector("#form-nuevo-pres").addEventListener("submit", async (e) => {
          e.preventDefault();
          try {
            await api.crearPresupuesto({
              mes_anio: mes,
              categoria_id: Number(bodyEl.querySelector("#np-cat").value),
              monto_limite: bodyEl.querySelector("#np-limite").value,
            });
            ctx.closeModal();
            ctx.toast("Presupuesto creado.", "success");
            await renderPresupuestos(container, ctx);
          } catch (err) {
            ctx.toast(err.message, "error");
          }
        });
      },
    });
  });

  // Copiar del mes anterior
  container.querySelector("#btn-copiar-mes").addEventListener("click", async () => {
    if (mes <= "1900-01") {
      ctx.toast("No hay un mes anterior disponible dentro del rango soportado (1900–2999).", "warn");
      return;
    }
    const mesAnt = desplazarMes(mes, -1);
    try {
      const previos = await api.listarPresupuestos({ mes_anio: mesAnt });
      if (!previos || previos.length === 0) {
        ctx.toast(`No hay presupuestos registrados en ${formatearMesLegible(mesAnt)}.`, "info");
        return;
      }
      const existentes = new Set(resumen.map((p) => p.categoria_id));
      const faltantes = previos.filter((p) => !existentes.has(p.categoria_id));
      if (faltantes.length === 0) {
        ctx.toast("Todas las categorías del mes anterior ya existen en este mes.", "info");
        return;
      }

      let creados = 0;
      for (const p of faltantes) {
        await api.crearPresupuesto({
          mes_anio: mes,
          categoria_id: p.categoria_id,
          monto_limite: p.monto_limite,
        });
        creados++;
      }
      ctx.toast(`Se copiaron ${creados} presupuestos desde ${formatearMesLegible(mesAnt)}.`, "success");
      await renderPresupuestos(container, ctx);
    } catch (err) {
      ctx.toast(err.message, "error");
    }
  });

  // Editar límite
  container.querySelectorAll("[data-edit-pres]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.editPres);
      const item = resumen.find((p) => p.presupuesto_id === id);
      if (!item) return;
      ctx.openModal({
        title: `Editar Presupuesto: ${item.categoria_nombre}`,
        html: `
          <form id="form-edit-pres" class="form-grid">
            <div class="form-field full">
              <label for="ep-limite">Nuevo límite mensual (${escapeHtml(item.mes_anio)})</label>
              <input id="ep-limite" type="number" step="0.01" min="0.01" class="input" value="${escapeHtml(item.monto_limite)}" required>
            </div>
            <div class="form-field full form-actions">
              <button type="button" class="btn btn-secondary" id="btn-cancel-ep">Cancelar</button>
              <button type="submit" class="btn btn-primary">Actualizar</button>
            </div>
          </form>
        `,
        onMount: (bodyEl) => {
          bodyEl.querySelector("#btn-cancel-ep").addEventListener("click", ctx.closeModal);
          bodyEl.querySelector("#form-edit-pres").addEventListener("submit", async (e) => {
            e.preventDefault();
            try {
              await api.actualizarPresupuesto(id, {
                monto_limite: bodyEl.querySelector("#ep-limite").value,
              });
              ctx.closeModal();
              ctx.toast("Presupuesto actualizado.", "success");
              await renderPresupuestos(container, ctx);
            } catch (err) {
              ctx.toast(err.message, "error");
            }
          });
        },
      });
    });
  });

  // Eliminar presupuesto
  container.querySelectorAll("[data-del-pres]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.delPres);
      const item = resumen.find((p) => p.presupuesto_id === id);
      if (!item) return;
      ctx.openModal({
        title: `Eliminar Presupuesto`,
        html: `
          <p>¿Confirmás eliminar el presupuesto de <strong>${escapeHtml(item.categoria_nombre)}</strong> para ${escapeHtml(item.mes_anio)}?</p>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" id="btn-cancel-dp">Cancelar</button>
            <button type="button" class="btn btn-danger" id="btn-confirm-dp">Eliminar</button>
          </div>
        `,
        onMount: (bodyEl) => {
          bodyEl.querySelector("#btn-cancel-dp").addEventListener("click", ctx.closeModal);
          bodyEl.querySelector("#btn-confirm-dp").addEventListener("click", async () => {
            try {
              await api.eliminarPresupuesto(id);
              ctx.closeModal();
              ctx.toast("Presupuesto eliminado.", "success");
              await renderPresupuestos(container, ctx);
            } catch (err) {
              ctx.toast(err.message, "error");
            }
          });
        },
      });
    });
  });
}

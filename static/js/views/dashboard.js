// static/js/views/dashboard.js
import { api } from "/static/js/api.js";
import { colorPorIndice, renderGraficoDona, renderGraficoEvolucion } from "/static/js/charts.js";
import {
  escapeHtml,
  formatearFechaHoraLocal,
  formatearMesLegible,
  formatearMoneda,
  formatearMonedaCorta,
  formatearPorcentaje,
} from "/static/js/format.js";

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

export async function renderDashboard(container, ctx) {
  const { state } = ctx;
  const mes = state.mesSeleccionado;
  const renderId = container.dataset.renderId || "";

  container.innerHTML = `<div class="loading-box">Cargando resumen financiero de ${escapeHtml(formatearMesLegible(mes))}...</div>`;

  let dash;
  try {
    dash = await api.dashboard({ mes_anio: mes, meses_evolucion: 6, limite_recientes: 6 });
  } catch (err) {
    if (container.dataset.renderId !== renderId) return;
    container.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message)}</div>`;
    return;
  }
  if (container.dataset.renderId !== renderId) return;

  const cuentasMap = new Map(state.cuentas.map((c) => [c.id, c.nombre]));
  const categoriasMap = new Map(state.categorias.map((c) => [c.id, c.nombre]));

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
  const flujo = dash.flujo_mensual;
  const comp = flujo.comparacion_mes_anterior;
  const pat = dash.patrimonio;
  const pres = dash.presupuestos;

  const balanceNum = Number(flujo.balance_neto);
  const balanceClass = balanceNum > 0 ? "text-ingreso" : balanceNum < 0 ? "text-egreso" : "";

  container.innerHTML = `
    ${onboardingHtml}

    <div class="view-header">
      <div>
        <span class="card-subtitle">Panorama del período</span>
        <strong>${escapeHtml(formatearMesLegible(dash.mes_anio))}</strong>
      </div>
      <div class="onboarding-actions">
        ${
          iaDisponible
            ? `<button type="button" class="btn btn-ia" id="btn-dash-ia">✦ Analizar mes con IA</button>`
            : ""
        }
      </div>
    </div>

    <section class="grid-4">
      <article class="kpi-card">
        <div class="kpi-label"><span>Patrimonio Total</span><span class="badge badge-accent">${pat.cantidad_cuentas} cuentas</span></div>
        <div class="kpi-value monto">${escapeHtml(formatearMoneda(pat.patrimonio_total))}</div>
        <div class="kpi-meta">Saldo acumulado actual</div>
      </article>

      <article class="kpi-card">
        <div class="kpi-label"><span>Ingresos del Mes</span><span>${flujo.cantidad_ingresos} mov.</span></div>
        <div class="kpi-value monto text-ingreso">${escapeHtml(formatearMoneda(flujo.ingresos_totales))}</div>
        <div class="kpi-meta">${renderVariacionBadge(comp?.variacion_ingresos_porcentaje, false)}</div>
      </article>

      <article class="kpi-card">
        <div class="kpi-label"><span>Egresos del Mes</span><span>${flujo.cantidad_egresos} mov.</span></div>
        <div class="kpi-value monto text-egreso">${escapeHtml(formatearMoneda(flujo.egresos_totales))}</div>
        <div class="kpi-meta">${renderVariacionBadge(comp?.variacion_egresos_porcentaje, true)}</div>
      </article>

      <article class="kpi-card">
        <div class="kpi-label">
          <span>Balance Neto</span>
          <span class="badge badge-neutral">Ahorro: ${escapeHtml(formatearPorcentaje(flujo.tasa_ahorro_porcentaje))}</span>
        </div>
        <div class="kpi-value monto ${balanceClass}">${escapeHtml(formatearMoneda(flujo.balance_neto))}</div>
        <div class="kpi-meta">${renderVariacionBadge(comp?.variacion_balance_porcentaje, false)}</div>
      </article>
    </section>

    <section class="grid-charts">
      <article class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Evolución Mensual</h2>
            <span class="card-subtitle">Ingresos vs. egresos (excluye transferencias internas)</span>
          </div>
          <div class="tabs" id="evol-range-tabs">
            <button type="button" class="tab-btn" data-meses="3">3M</button>
            <button type="button" class="tab-btn active" data-meses="6">6M</button>
            <button type="button" class="tab-btn" data-meses="12">12M</button>
            <button type="button" class="tab-btn" data-meses="18">18M</button>
            <button type="button" class="tab-btn" data-meses="24">24M</button>
          </div>
        </div>
        <div id="dash-evol-chart" class="chart-box"></div>
      </article>

      <article class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Por Categoría</h2>
            <span class="card-subtitle">${escapeHtml(formatearMesLegible(dash.mes_anio))}</span>
          </div>
          <div class="tabs" id="cat-tipo-tabs">
            <button type="button" class="tab-btn active" data-tipo="EGRESO">Egresos</button>
            <button type="button" class="tab-btn" data-tipo="INGRESO">Ingresos</button>
          </div>
        </div>
        <div id="dash-cat-chart" class="chart-box"></div>
      </article>
    </section>

    <section class="grid-3">
      <article class="card">
        <div class="card-header">
          <h2 class="card-title">Cuentas y Liquidez</h2>
          <a href="#cuentas" class="btn btn-ghost btn-sm">Gestionar →</a>
        </div>
        <div class="stack-list">
          ${
            pat.cuentas.length === 0
              ? `<div class="empty-state">Aún no tenés cuentas creadas.</div>`
              : pat.cuentas
                  .map(
                    (c) => `
                  <div class="list-item">
                    <div>
                      <strong>${escapeHtml(c.nombre)}</strong>
                      <div class="card-subtitle">${escapeHtml(c.tipo)} · ${escapeHtml(formatearPorcentaje(c.porcentaje_total))}</div>
                    </div>
                    <strong class="monto">${escapeHtml(formatearMoneda(c.saldo_actual))}</strong>
                  </div>
                `
                  )
                  .join("")
          }
        </div>
      </article>

      <article class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Presupuestos del Mes</h2>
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

      <article class="card">
        <div class="card-header">
          <h2 class="card-title">Últimos Movimientos</h2>
          <a href="#movimientos" class="btn btn-ghost btn-sm">Ver todos →</a>
        </div>
        <div class="stack-list">
          ${
            dash.ultimas_transacciones.length === 0
              ? `<div class="empty-state">Sin transacciones registradas en este mes.</div>`
              : dash.ultimas_transacciones
                  .map((tx) => {
                    const esIng = tx.tipo === "INGRESO";
                    const signo = esIng ? "+" : "-";
                    const cls = esIng ? "text-ingreso" : "text-egreso";
                    const ctaNom = cuentasMap.get(tx.cuenta_id) || `#${tx.cuenta_id}`;
                    const catNom = categoriasMap.get(tx.categoria_id) || `#${tx.categoria_id}`;
                    return `
                      <div class="list-item">
                        <div style="min-width:0;">
                          <strong style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(tx.motivo)}</strong>
                          <div class="card-subtitle">${escapeHtml(ctaNom)} · ${escapeHtml(catNom)} · ${escapeHtml(formatearFechaHoraLocal(tx.fecha))}</div>
                        </div>
                        <strong class="monto ${cls}" style="flex-shrink:0;">${signo}${escapeHtml(formatearMoneda(tx.monto))}</strong>
                      </div>
                    `;
                  })
                  .join("")
          }
        </div>
      </article>
    </section>
  `;

  // Onboarding handlers
  container.querySelector("#btn-onb-cuenta")?.addEventListener("click", () => ctx.abrirModalNuevaCuenta());
  container.querySelector("#btn-onb-cats")?.addEventListener("click", () => ctx.cargarCategoriasSugeridas());
  container.querySelector("#btn-dash-ia")?.addEventListener("click", () => ctx.analizarMesDesdeDashboard());

  // Render charts
  const evolBox = container.querySelector("#dash-evol-chart");
  const catBox = container.querySelector("#dash-cat-chart");

  renderGraficoEvolucion(evolBox, dash.evolucion_mensual.serie, formatearMoneda);

  const renderDonaCategorias = (dist) => {
    const items = dist.categorias.map((c, idx) => ({
      etiqueta: c.categoria_nombre,
      monto: c.monto_total,
      porcentaje: c.porcentaje_total,
      color: colorPorIndice(idx),
    }));
    renderGraficoDona(
      catBox,
      items,
      formatearMonedaCorta(dist.total_periodo),
      formatearMoneda
    );
  };
  renderDonaCategorias(dash.egresos_por_categoria);

  // Selector 6M / 12M
  let evolReqSeq = 0;
  container.querySelectorAll("#evol-range-tabs button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      container.querySelectorAll("#evol-range-tabs button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const meses = Number(btn.dataset.meses || 6);
      const seq = ++evolReqSeq;
      try {
        const evol = await api.evolucion({ meses, mes_hasta: mes });
        if (seq !== evolReqSeq || container.dataset.renderId !== renderId) return;
        renderGraficoEvolucion(evolBox, evol.serie, formatearMoneda);
      } catch (err) {
        ctx.toast(err.message, "error");
      }
    });
  });

  // Toggle EGRESO / INGRESO en dona
  let catReqSeq = 0;
  container.querySelectorAll("#cat-tipo-tabs button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      container.querySelectorAll("#cat-tipo-tabs button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tipo = btn.dataset.tipo || "EGRESO";
      const seq = ++catReqSeq;
      try {
        const dist = await api.categoriasReporte({ mes_anio: mes, tipo });
        if (seq !== catReqSeq || container.dataset.renderId !== renderId) return;
        renderDonaCategorias(dist);
      } catch (err) {
        ctx.toast(err.message, "error");
      }
    });
  });
}

// static/js/views/movimientos.js
import { api } from "/static/js/api.js";
import {
  descargarCSV,
  escapeHtml,
  formatearFechaHoraLocal,
  formatearMontoCuenta,
  inputLocalAIsoUtc,
  isoUtcParaInputLocal,
} from "/static/js/format.js";

let pestanaActiva = "transacciones";
let listaActual = [];

export async function renderMovimientos(container, ctx) {
  const { state } = ctx;
  const cuentasObjMap = new Map(state.cuentas.map((c) => [c.id, c]));
  const cuentasMap = new Map(state.cuentas.map((c) => [c.id, c.nombre]));
  const categoriasMap = new Map(state.categorias.map((c) => [c.id, c.nombre]));

  const opcionesCuentas = state.cuentas
    .map((c) => `<option value="${c.id}">${escapeHtml(c.nombre)}</option>`)
    .join("");
  const opcionesCategorias = state.categorias
    .map((c) => `<option value="${c.id}">${escapeHtml(c.nombre)}</option>`)
    .join("");

  container.innerHTML = `
    <div class="view-header">
      <div class="tabs" id="mov-tabs">
        <button type="button" class="tab-btn ${pestanaActiva === "transacciones" ? "active" : ""}" data-tab="transacciones">Transacciones</button>
        <button type="button" class="tab-btn ${pestanaActiva === "transferencias" ? "active" : ""}" data-tab="transferencias">Transferencias</button>
      </div>
      <div class="onboarding-actions">
        <button type="button" class="btn btn-secondary" id="btn-exportar-csv">Exportar CSV</button>
        <button type="button" class="btn btn-primary" id="btn-mov-nuevo">+ Nuevo</button>
      </div>
    </div>

    <section class="card">
      <form id="mov-filtros-form" class="filters-bar">
        <div class="form-field">
          <label for="f-busqueda">Buscar por motivo</label>
          <input type="search" id="f-busqueda" class="input" placeholder="Ej. supermercado...">
        </div>
        <div class="form-field">
          <label for="f-cuenta">Cuenta</label>
          <select id="f-cuenta" class="input">
            <option value="">Todas</option>
            ${opcionesCuentas}
          </select>
        </div>
        ${
          pestanaActiva === "transacciones"
            ? `
          <div class="form-field">
            <label for="f-categoria">Categoría</label>
            <select id="f-categoria" class="input">
              <option value="">Todas</option>
              ${opcionesCategorias}
            </select>
          </div>
          <div class="form-field">
            <label for="f-tipo">Tipo</label>
            <select id="f-tipo" class="input">
              <option value="">Todos</option>
              <option value="EGRESO">Egreso</option>
              <option value="INGRESO">Ingreso</option>
            </select>
          </div>
        `
            : ""
        }
        <div class="form-field">
          <label for="f-desde">Desde</label>
          <input type="datetime-local" id="f-desde" class="input">
        </div>
        <div class="form-field">
          <label for="f-hasta">Hasta</label>
          <input type="datetime-local" id="f-hasta" class="input">
        </div>
        <div class="form-field" style="flex-direction:row;gap:8px;">
          <button type="submit" class="btn btn-primary">Filtrar</button>
          <button type="button" class="btn btn-secondary" id="btn-limpiar-filtros">Limpiar</button>
        </div>
      </form>
    </section>

    <section class="card">
      <div class="card-header">
        <h2 class="card-title" id="mov-tabla-titulo">${pestanaActiva === "transacciones" ? "Historial de Transacciones" : "Historial de Transferencias"}</h2>
        <span class="card-subtitle" id="mov-contador">Cargando...</span>
      </div>
      <div id="mov-tabla-wrap" class="table-wrap">
        <div class="loading-box">Cargando movimientos...</div>
      </div>
    </section>
  `;

  const formFiltros = container.querySelector("#mov-filtros-form");
  const inputBusqueda = container.querySelector("#f-busqueda");
  const tablaWrap = container.querySelector("#mov-tabla-wrap");
  const contador = container.querySelector("#mov-contador");

  const pintarTabla = () => {
    const q = (inputBusqueda.value || "").trim().toLowerCase();
    const filtrados = q
      ? listaActual.filter((item) => (item.motivo || "").toLowerCase().includes(q))
      : listaActual;

    contador.textContent =
      listaActual.length >= 500 && filtrados.length === listaActual.length
        ? `${filtrados.length} registros (límite máximo de vista)`
        : `${filtrados.length} registros`;

    if (filtrados.length === 0) {
      tablaWrap.innerHTML = `<div class="empty-state">No hay movimientos que coincidan con los filtros.</div>`;
      return;
    }

    if (pestanaActiva === "transacciones") {
      tablaWrap.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Motivo</th>
              <th>Cuenta</th>
              <th>Categoría</th>
              <th>Tipo</th>
              <th class="num">Monto</th>
              <th class="num">Acciones</th>
            </tr>
          </thead>
          <tbody>
            ${filtrados
              .map((tx) => {
                const cta = cuentasObjMap.get(tx.cuenta_id);
                const monedaTx = cta?.moneda || "ARS";
                const esIng = tx.tipo === "INGRESO";
                const cls = esIng ? "text-ingreso" : "text-egreso";
                const badgeCls = esIng ? "badge-ingreso" : "badge-egreso";
                const signo = esIng ? "+" : "-";
                return `
                  <tr>
                    <td data-label="Fecha" class="tabular">${escapeHtml(formatearFechaHoraLocal(tx.fecha))}</td>
                    <td data-label="Motivo"><strong>${escapeHtml(tx.motivo)}</strong></td>
                    <td data-label="Cuenta">${escapeHtml(cuentasMap.get(tx.cuenta_id) || `#${tx.cuenta_id}`)}</td>
                    <td data-label="Categoría">${escapeHtml(categoriasMap.get(tx.categoria_id) || `#${tx.categoria_id}`)}</td>
                    <td data-label="Tipo"><span class="badge ${badgeCls}">${escapeHtml(tx.tipo)}</span></td>
                    <td data-label="Monto" class="num monto ${cls}"><strong>${signo}${escapeHtml(formatearMontoCuenta(tx.monto, monedaTx))}</strong></td>
                    <td data-label="Acciones" class="num">
                      <div class="row-actions">
                        <button type="button" class="btn btn-secondary btn-sm" data-edit="${tx.id}">Editar</button>
                        <button type="button" class="btn btn-danger btn-sm" data-del="${tx.id}">Eliminar</button>
                      </div>
                    </td>
                  </tr>
                `;
              })
              .join("")}
          </tbody>
        </table>
      `;
    } else {
      tablaWrap.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Motivo</th>
              <th>Origen</th>
              <th>Destino</th>
              <th class="num">Monto</th>
              <th class="num">Acciones</th>
            </tr>
          </thead>
          <tbody>
            ${filtrados
              .map((tr) => {
                const monedaTr = cuentasObjMap.get(tr.cuenta_origen_id)?.moneda || "ARS";
                return `
                <tr>
                  <td data-label="Fecha" class="tabular">${escapeHtml(formatearFechaHoraLocal(tr.fecha))}</td>
                  <td data-label="Motivo"><strong>${escapeHtml(tr.motivo)}</strong></td>
                  <td data-label="Origen">${escapeHtml(cuentasMap.get(tr.cuenta_origen_id) || `#${tr.cuenta_origen_id}`)}</td>
                  <td data-label="Destino">${escapeHtml(cuentasMap.get(tr.cuenta_destino_id) || `#${tr.cuenta_destino_id}`)}</td>
                  <td data-label="Monto" class="num monto text-accent"><strong>${escapeHtml(formatearMontoCuenta(tr.monto, monedaTr))}</strong></td>
                  <td data-label="Acciones" class="num">
                    <div class="row-actions">
                      <button type="button" class="btn btn-secondary btn-sm" data-edit="${tr.id}">Editar</button>
                      <button type="button" class="btn btn-danger btn-sm" data-del="${tr.id}">Eliminar</button>
                    </div>
                  </td>
                </tr>
              `;
              })
              .join("")}
          </tbody>
        </table>
      `;
    }

    // Acciones editar / eliminar
    tablaWrap.querySelectorAll("[data-edit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.edit);
        const item = listaActual.find((x) => x.id === id);
        if (!item) return;
        if (pestanaActiva === "transacciones") {
          abrirModalEditarTransaccion(item, ctx);
        } else {
          abrirModalEditarTransferencia(item, ctx);
        }
      });
    });

    tablaWrap.querySelectorAll("[data-del]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.del);
        const item = listaActual.find((x) => x.id === id);
        if (!item) return;
        abrirModalEliminarMovimiento(item, pestanaActiva, ctx, cargarLista);
      });
    });
  };

  const cargarLista = async () => {
    listaActual = [];
    contador.textContent = "Cargando...";
    tablaWrap.innerHTML = `<div class="loading-box">Consultando ${pestanaActiva}...</div>`;
    const cuentaVal = container.querySelector("#f-cuenta").value;
    const desdeVal = inputLocalAIsoUtc(container.querySelector("#f-desde").value);
    const hastaVal = inputLocalAIsoUtc(container.querySelector("#f-hasta").value);

    try {
      if (pestanaActiva === "transacciones") {
        const catVal = container.querySelector("#f-categoria").value;
        const tipoVal = container.querySelector("#f-tipo").value;
        listaActual = await api.listarTransacciones({
          cuenta_id: cuentaVal || null,
          categoria_id: catVal || null,
          tipo: tipoVal || null,
          fecha_desde: desdeVal,
          fecha_hasta: hastaVal,
          limit: 500,
        });
      } else {
        listaActual = await api.listarTransferencias({
          cuenta_id: cuentaVal || null,
          fecha_desde: desdeVal,
          fecha_hasta: hastaVal,
          limit: 500,
        });
      }
      pintarTabla();
    } catch (err) {
      listaActual = [];
      contador.textContent = "0 registros";
      tablaWrap.innerHTML = `<div class="empty-state text-egreso">${escapeHtml(err.message)}</div>`;
    }
  };

  // Tabs
  container.querySelectorAll("#mov-tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      pestanaActiva = btn.dataset.tab;
      renderMovimientos(container, ctx);
    });
  });

  container.querySelector("#btn-mov-nuevo").addEventListener("click", () => {
    ctx.openNuevoMovimiento(pestanaActiva === "transferencias" ? "TRANSFERENCIA" : "EGRESO");
  });

  formFiltros.addEventListener("submit", (e) => {
    e.preventDefault();
    cargarLista();
  });

  container.querySelector("#btn-limpiar-filtros").addEventListener("click", () => {
    formFiltros.reset();
    cargarLista();
  });

  inputBusqueda.addEventListener("input", pintarTabla);

  container.querySelector("#btn-exportar-csv").addEventListener("click", () => {
    const q = (inputBusqueda.value || "").trim().toLowerCase();
    const filtrados = q
      ? listaActual.filter((item) => (item.motivo || "").toLowerCase().includes(q))
      : listaActual;
    if (filtrados.length === 0) {
      ctx.toast("No hay movimientos para exportar.", "warn");
      return;
    }
    if (pestanaActiva === "transacciones") {
      descargarCSV(
        "transacciones_economytracker.csv",
        ["ID", "Fecha (Local)", "Motivo", "Cuenta", "Categoría", "Tipo", "Moneda", "Monto"],
        filtrados.map((tx) => [
          tx.id,
          formatearFechaHoraLocal(tx.fecha),
          tx.motivo,
          cuentasMap.get(tx.cuenta_id) || tx.cuenta_id,
          categoriasMap.get(tx.categoria_id) || tx.categoria_id,
          tx.tipo,
          cuentasObjMap.get(tx.cuenta_id)?.moneda || "ARS",
          tx.monto,
        ])
      );
    } else {
      descargarCSV(
        "transferencias_economytracker.csv",
        ["ID", "Fecha (Local)", "Motivo", "Cuenta Origen", "Cuenta Destino", "Moneda", "Monto"],
        filtrados.map((tr) => [
          tr.id,
          formatearFechaHoraLocal(tr.fecha),
          tr.motivo,
          cuentasMap.get(tr.cuenta_origen_id) || tr.cuenta_origen_id,
          cuentasMap.get(tr.cuenta_destino_id) || tr.cuenta_destino_id,
          cuentasObjMap.get(tr.cuenta_origen_id)?.moneda || "ARS",
          tr.monto,
        ])
      );
    }
    ctx.toast("Archivo CSV exportado correctamente.", "success");
  });

  await cargarLista();
}

function abrirModalEditarTransaccion(tx, ctx) {
  const { state } = ctx;
  const opcCuentas = state.cuentas
    .map(
      (c) =>
        `<option value="${c.id}" ${c.id === tx.cuenta_id ? "selected" : ""}>${escapeHtml(c.nombre)} (${escapeHtml(formatearMontoCuenta(c.saldo_actual, c.moneda || "ARS"))})</option>`
    )
    .join("");
  const opcCats = state.categorias
    .map(
      (c) =>
        `<option value="${c.id}" ${c.id === tx.categoria_id ? "selected" : ""}>${escapeHtml(c.nombre)}</option>`
    )
    .join("");

  ctx.openModal({
    title: `Editar Transacción #${tx.id}`,
    html: `
      <form id="form-edit-tx" class="form-grid">
        <div class="form-field">
          <label for="etx-tipo">Tipo</label>
          <select id="etx-tipo" class="input" required>
            <option value="EGRESO" ${tx.tipo === "EGRESO" ? "selected" : ""}>EGRESO</option>
            <option value="INGRESO" ${tx.tipo === "INGRESO" ? "selected" : ""}>INGRESO</option>
          </select>
        </div>
        <div class="form-field">
          <label for="etx-monto">Monto</label>
          <input id="etx-monto" type="number" step="0.01" min="0.01" class="input" value="${escapeHtml(tx.monto)}" required>
        </div>
        <div class="form-field full">
          <label for="etx-motivo">Motivo</label>
          <input id="etx-motivo" type="text" maxlength="255" class="input" value="${escapeHtml(tx.motivo)}" required>
        </div>
        <div class="form-field">
          <label for="etx-cuenta">Cuenta</label>
          <select id="etx-cuenta" class="input" required>${opcCuentas}</select>
        </div>
        <div class="form-field">
          <label for="etx-cat">Categoría</label>
          <select id="etx-cat" class="input" required>${opcCats}</select>
        </div>
        <div class="form-field full">
          <label for="etx-fecha">Fecha y hora (local)</label>
          <input id="etx-fecha" type="datetime-local" class="input" value="${escapeHtml(isoUtcParaInputLocal(tx.fecha))}" required>
        </div>
        <div class="form-field full form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-etx">Cancelar</button>
          <button type="submit" class="btn btn-primary">Guardar cambios</button>
        </div>
      </form>
    `,
    onMount: (bodyEl) => {
      bodyEl.querySelector("#btn-cancel-etx").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#form-edit-tx").addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
          tipo: bodyEl.querySelector("#etx-tipo").value,
          monto: bodyEl.querySelector("#etx-monto").value,
          motivo: bodyEl.querySelector("#etx-motivo").value.trim(),
          cuenta_id: Number(bodyEl.querySelector("#etx-cuenta").value),
          categoria_id: Number(bodyEl.querySelector("#etx-cat").value),
          fecha: inputLocalAIsoUtc(bodyEl.querySelector("#etx-fecha").value),
        };
        try {
          const res = await ctx.ejecutarConConfirmacionAhorros(({ confirmar_uso_ahorros, ahorro_origen_id }) =>
            api.actualizarTransaccion(tx.id, {
              ...payload,
              confirmar_uso_ahorros,
              ahorro_origen_id,
            })
          );
          if (!res.confirmado) return;
          ctx.closeModal();
          ctx.toast(
            res.usoAhorros
              ? "Transacción actualizada (ajuste cubierto con ahorros)."
              : "Transacción actualizada.",
            res.usoAhorros ? "warn" : "success"
          );
          await ctx.refreshAll();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

function abrirModalEditarTransferencia(tr, ctx) {
  const { state } = ctx;
  const renderOpts = (selectedId) =>
    state.cuentas
      .map(
        (c) =>
          `<option value="${c.id}" ${c.id === selectedId ? "selected" : ""}>${escapeHtml(c.nombre)} (${escapeHtml(formatearMontoCuenta(c.saldo_actual, c.moneda || "ARS"))})</option>`
      )
      .join("");

  ctx.openModal({
    title: `Editar Transferencia #${tr.id}`,
    html: `
      <form id="form-edit-tr" class="form-grid">
        <div class="form-field">
          <label for="etr-origen">Cuenta origen</label>
          <select id="etr-origen" class="input" required>${renderOpts(tr.cuenta_origen_id)}</select>
        </div>
        <div class="form-field">
          <label for="etr-destino">Cuenta destino</label>
          <select id="etr-destino" class="input" required>${renderOpts(tr.cuenta_destino_id)}</select>
        </div>
        <div class="form-field">
          <label for="etr-monto">Monto</label>
          <input id="etr-monto" type="number" step="0.01" min="0.01" class="input" value="${escapeHtml(tr.monto)}" required>
        </div>
        <div class="form-field">
          <label for="etr-fecha">Fecha y hora (local)</label>
          <input id="etr-fecha" type="datetime-local" class="input" value="${escapeHtml(isoUtcParaInputLocal(tr.fecha))}" required>
        </div>
        <div class="form-field full">
          <label for="etr-motivo">Motivo</label>
          <input id="etr-motivo" type="text" maxlength="255" class="input" value="${escapeHtml(tr.motivo)}" required>
        </div>
        <div class="form-field full form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-etr">Cancelar</button>
          <button type="submit" class="btn btn-primary">Guardar cambios</button>
        </div>
      </form>
    `,
    onMount: (bodyEl) => {
      bodyEl.querySelector("#btn-cancel-etr").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#form-edit-tr").addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
          cuenta_origen_id: Number(bodyEl.querySelector("#etr-origen").value),
          cuenta_destino_id: Number(bodyEl.querySelector("#etr-destino").value),
          monto: bodyEl.querySelector("#etr-monto").value,
          motivo: bodyEl.querySelector("#etr-motivo").value.trim(),
          fecha: inputLocalAIsoUtc(bodyEl.querySelector("#etr-fecha").value),
        };
        try {
          await api.actualizarTransferencia(tr.id, payload);
          ctx.closeModal();
          ctx.toast("Transferencia actualizada.", "success");
          await ctx.refreshAll();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

function abrirModalEliminarMovimiento(item, tipoVista, ctx, recargar) {
  const etiqueta = tipoVista === "transacciones" ? "transacción" : "transferencia";
  const ctaId = tipoVista === "transacciones" ? item.cuenta_id : item.cuenta_origen_id;
  const cta = ctx.state.cuentas.find((c) => c.id === ctaId);
  const moneda = cta?.moneda || "ARS";
  ctx.openModal({
    title: `Eliminar ${etiqueta} #${item.id}`,
    html: `
      <p>¿Confirmás eliminar <strong>${escapeHtml(item.motivo)}</strong> por <strong class="monto">${escapeHtml(formatearMontoCuenta(item.monto, moneda))}</strong>?</p>
      <p class="card-subtitle">Esta acción revertirá automáticamente su impacto sobre el saldo de las cuentas involucradas (si una cuenta quedara negativa, el sistema lo rechazará).</p>
      <div class="form-actions">
        <button type="button" class="btn btn-secondary" id="btn-cancel-del">Cancelar</button>
        <button type="button" class="btn btn-danger" id="btn-confirm-del">Eliminar definitivamente</button>
      </div>
    `,
    onMount: (bodyEl) => {
      bodyEl.querySelector("#btn-cancel-del").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#btn-confirm-del").addEventListener("click", async () => {
        try {
          if (tipoVista === "transacciones") {
            const res = await ctx.ejecutarConConfirmacionAhorros(({ confirmar_uso_ahorros, ahorro_origen_id }) =>
              api.eliminarTransaccion(item.id, {
                confirmar_uso_ahorros,
                ahorro_origen_id,
              })
            );
            if (!res.confirmado) return;
            ctx.closeModal();
            ctx.toast(
              res.usoAhorros
                ? "Registro eliminado (diferencia descontada de ahorros)."
                : "Registro eliminado y saldos actualizados.",
              res.usoAhorros ? "warn" : "success"
            );
          } else {
            await api.eliminarTransferencia(item.id);
            ctx.closeModal();
            ctx.toast("Registro eliminado y saldos actualizados.", "success");
          }
          await ctx.refreshCatalogs();
          await recargar();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

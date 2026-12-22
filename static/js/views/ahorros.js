// static/js/views/ahorros.js
import { api } from "/static/js/api.js";
import { ICONS } from "/static/js/icons.js";
import {
  escapeHtml,
  formatearFechaHoraLocal,
  formatearMesLegible,
  formatearMoneda,
  formatearPorcentaje,
} from "/static/js/format.js";

const ICONOS_AHORRO = ["$", "US$", "€", "◈", "◇", "▪", "↗", "%", "#"];
let filtroActual = "todos";

export async function renderAhorros(container, ctx) {
  const { state } = ctx;
  const renderId = container.dataset.renderId || "";
  const mes = state.mesSeleccionado;
  container.innerHTML = `<div class="loading-box">Cargando tus ahorros e hitos...</div>`;

  let resumen;
  let ahorros;
  try {
    [resumen, ahorros] = await Promise.all([
      api.resumenAhorros({ mes_anio: mes }),
      api.listarAhorros(),
    ]);
    if (container.dataset.renderId !== renderId) return;
    state.resumenAhorros = resumen;
  } catch (err) {
    if (container.dataset.renderId !== renderId) return;
    container.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message)}</div>`;
    return;
  }

  const totalHitos = ahorros.reduce((acc, a) => acc + (a.hitos_totales || 0), 0);
  const hitosLogrados = ahorros.reduce((acc, a) => acc + (a.hitos_alcanzados || 0), 0);
  const totalAhNum = Number(resumen.total_ahorrado || 0);
  const saldoLibreNum = Number(resumen.saldo_libre_disponible || 0);
  const usadoGastosNum = Number(resumen.usado_por_gastos_mes_periodo || 0);

  const filtrados = ahorros.filter((a) => {
    if (filtroActual === "con_meta") return a.tiene_meta;
    if (filtroActual === "sin_meta") return !a.tiene_meta;
    return true;
  });

  const recargarVista = async () => {
    await ctx.refreshCatalogs();
    await renderAhorros(container, ctx);
  };

  container.innerHTML = `
    <div class="grid-4">
      <article class="kpi-card">
        <div class="kpi-label">
          <span>Total Ahorrado</span>
          <span class="badge badge-ingreso">${escapeHtml(formatearPorcentaje(resumen.porcentaje_patrimonio_ahorrado))} pat.</span>
        </div>
        <div class="kpi-value monto text-ingreso">${escapeHtml(formatearMoneda(resumen.total_ahorrado))}</div>
        <div class="kpi-meta">${resumen.cantidad_ahorros} alcancías o fondos activos</div>
      </article>

      <article class="kpi-card">
        <div class="kpi-label">
          <span>Saldo Libre Disponible</span>
          <span class="badge ${saldoLibreNum <= 0 && totalAhNum > 0 ? "badge-alerta" : "badge-accent"}">
            ${saldoLibreNum <= 0 && totalAhNum > 0 ? "Sin margen libre" : "Para gastar"}
          </span>
        </div>
        <div class="kpi-value monto ${saldoLibreNum <= 0 && totalAhNum > 0 ? "text-alerta" : ""}">
          ${escapeHtml(formatearMoneda(resumen.saldo_libre_disponible))}
        </div>
        <div class="kpi-meta">Patrimonio: ${escapeHtml(formatearMoneda(resumen.patrimonio_total))}</div>
      </article>

      <article class="kpi-card">
        <div class="kpi-label">
          <span>Actividad en ${escapeHtml(formatearMesLegible(mes))}</span>
          ${
            usadoGastosNum > 0
              ? `<span class="badge badge-egreso">${resumen.cantidad_alertas_uso_ahorro_mes} alertas gasto</span>`
              : `<span class="badge badge-neutral">Flujo ahorro</span>`
          }
        </div>
        <div class="kpi-value monto text-accent">+${escapeHtml(formatearMoneda(resumen.depositado_mes_periodo))}</div>
        <div class="kpi-meta">
          Retiros: ${escapeHtml(formatearMoneda(resumen.retirado_mes_periodo))}
          ${usadoGastosNum > 0 ? ` · Usado p/ gastos: ${escapeHtml(formatearMoneda(usadoGastosNum))}` : ""}
        </div>
      </article>

      <article class="kpi-card">
        <div class="kpi-label">
          <span>Metas e Hitos</span>
          <span class="badge badge-accent">${hitosLogrados} / ${totalHitos} hitos</span>
        </div>
        <div class="kpi-value monto">${resumen.cantidad_metas_completadas} / ${resumen.cantidad_con_meta}</div>
        <div class="kpi-meta">${resumen.cantidad_sin_meta} abiertos por hitos (sin meta fija)</div>
      </article>
    </div>

    ${
      saldoLibreNum <= 0 && totalAhNum > 0
        ? `
      <div class="warning-banner">
        <div>
          <strong>Todo tu saldo actual está en ahorros:</strong>
          tu patrimonio actual (${escapeHtml(formatearMoneda(resumen.patrimonio_total))}) coincide con tus ahorros reservados.
          Si registrás un egreso sin ingresos previos, el sistema te advertirá antes de descontarlo de tus ahorros.
        </div>
      </div>
    `
        : ""
    }

    <div class="view-header">
      <div class="tabs" id="ahorros-filtros">
        <button type="button" class="tab-btn ${filtroActual === "todos" ? "active" : ""}" data-filtro="todos">Todos (${ahorros.length})</button>
        <button type="button" class="tab-btn ${filtroActual === "con_meta" ? "active" : ""}" data-filtro="con_meta">Con meta (${resumen.cantidad_con_meta})</button>
        <button type="button" class="tab-btn ${filtroActual === "sin_meta" ? "active" : ""}" data-filtro="sin_meta">Sin meta / Hitos (${resumen.cantidad_sin_meta})</button>
      </div>
      <button type="button" class="btn btn-primary" id="btn-nuevo-ahorro">+ Nuevo Ahorro</button>
    </div>

    ${
      filtrados.length === 0
        ? `
      <section class="card empty-state">
        <p style="margin:0 0 12px;">
          ${
            ahorros.length === 0
              ? "Todavía no creaste alcancías ni metas de ahorro. Creá una con meta fija o abierta por hitos."
              : "No hay ahorros que coincidan con este filtro."
          }
        </p>
        ${
          ahorros.length === 0
            ? `<button type="button" class="btn btn-primary" id="btn-empty-ahorro">+ Crear primer ahorro</button>`
            : ""
        }
      </section>
    `
        : `
      <section class="ahorros-grid">
        ${filtrados.map((a) => renderTarjetaAhorro(a)).join("")}
      </section>
    `
    }
  `;

  container.querySelectorAll("#ahorros-filtros button").forEach((btn) => {
    btn.addEventListener("click", () => {
      filtroActual = btn.dataset.filtro || "todos";
      renderAhorros(container, ctx);
    });
  });

  const abrirNuevo = () => abrirModalFormAhorro(null, resumen.saldo_libre_disponible, ctx, recargarVista);
  container.querySelector("#btn-nuevo-ahorro")?.addEventListener("click", abrirNuevo);
  container.querySelector("#btn-empty-ahorro")?.addEventListener("click", abrirNuevo);

  container.querySelectorAll("[data-dep-ahorro]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = ahorros.find((x) => x.id === Number(btn.dataset.depAhorro));
      if (a) abrirModalMovimientoAhorro(a, "DEPOSITO", resumen.saldo_libre_disponible, ctx, recargarVista);
    });
  });

  container.querySelectorAll("[data-ret-ahorro]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = ahorros.find((x) => x.id === Number(btn.dataset.retAhorro));
      if (a) abrirModalMovimientoAhorro(a, "RETIRO", resumen.saldo_libre_disponible, ctx, recargarVista);
    });
  });

  container.querySelectorAll("[data-hist-ahorro]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = ahorros.find((x) => x.id === Number(btn.dataset.histAhorro));
      if (a) abrirModalHistorialYHitos(a, ctx, recargarVista);
    });
  });

  container.querySelectorAll("[data-add-hito]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = ahorros.find((x) => x.id === Number(btn.dataset.addHito));
      if (a) abrirModalAgregarHito(a, ctx, recargarVista);
    });
  });

  container.querySelectorAll("[data-edit-ahorro]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = ahorros.find((x) => x.id === Number(btn.dataset.editAhorro));
      if (a) abrirModalFormAhorro(a, resumen.saldo_libre_disponible, ctx, recargarVista);
    });
  });

  container.querySelectorAll("[data-del-ahorro]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const a = ahorros.find((x) => x.id === Number(btn.dataset.delAhorro));
      if (!a) return;
      ctx.openModal({
        title: `Eliminar "${a.nombre}"`,
        html: `
          <p>¿Confirmás eliminar el ahorro <strong>${escapeHtml(a.nombre)}</strong>?</p>
          <p class="card-subtitle">
            Los <strong class="monto">${escapeHtml(formatearMoneda(a.monto_actual))}</strong> reservados volverán a quedar como saldo libre disponible en tus cuentas (no se pierde dinero de tus cuentas).
          </p>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" id="btn-cancel-dah">Cancelar</button>
            <button type="button" class="btn btn-danger" id="btn-confirm-dah">Eliminar ahorro</button>
          </div>
        `,
        onMount: (bodyEl) => {
          bodyEl.querySelector("#btn-cancel-dah").addEventListener("click", ctx.closeModal);
          bodyEl.querySelector("#btn-confirm-dah").addEventListener("click", async () => {
            try {
              await api.eliminarAhorro(a.id);
              ctx.closeModal();
              ctx.toast("Ahorro eliminado y saldo liberado.", "success");
              await recargarVista();
            } catch (err) {
              ctx.toast(err.message, "error");
            }
          });
        },
      });
    });
  });
}

function renderTarjetaAhorro(a) {
  const tieneMeta = Boolean(a.tiene_meta && a.monto_objetivo);
  const pct = tieneMeta
    ? Math.min(100, Math.max(0, Number(a.porcentaje_progreso || 0)))
    : a.porcentaje_proximo_hito !== null && a.porcentaje_proximo_hito !== undefined
    ? Math.min(100, Math.max(0, Number(a.porcentaje_proximo_hito)))
    : 100;

  const badgeHtml = tieneMeta
    ? a.completado
      ? `<span class="badge badge-ingreso">Meta cumplida</span>`
      : `<span class="badge badge-accent">${escapeHtml(formatearPorcentaje(a.porcentaje_progreso))} de meta</span>`
    : `<span class="badge badge-neutral">Sin meta · ${a.hitos_alcanzados}/${a.hitos_totales} hitos</span>`;

  const subDetalle = tieneMeta
    ? a.completado
      ? `Objetivo de ${formatearMoneda(a.monto_objetivo)} alcanzado`
      : `Meta: ${formatearMoneda(a.monto_objetivo)} · Faltan ${formatearMoneda(a.monto_faltante_meta)}`
    : a.proximo_hito_titulo
    ? `Próximo hito: ${a.proximo_hito_titulo} (${formatearMoneda(a.proximo_hito_monto)}) · Faltan ${formatearMoneda(a.monto_faltante_proximo_hito)}`
    : a.hitos_totales > 0
    ? "Todos los hitos actuales completados"
    : "Ahorro libre — agregá hitos para seguir tu progreso";

  const hitosHtml = (a.hitos || [])
    .map((h) => {
      const cls = h.alcanzado ? "alcanzado" : "";
      const mark = h.alcanzado ? "✓" : "○";
      return `<span class="hito-chip ${cls}" title="${escapeHtml(h.titulo)}">${mark} ${escapeHtml(h.titulo)} · <span class="monto">${escapeHtml(formatearMoneda(h.monto_hito))}</span></span>`;
    })
    .join("");

  return `
    <article class="card ahorro-card" style="border-top: 2px solid ${escapeHtml(a.color || "#22a06b")};">
      <div class="card-header" style="margin-bottom:0;">
        <div class="ahorro-title-row">
          ${
            a.icono
              ? `<div class="ahorro-badge-icon" style="border-color:${escapeHtml(a.color || "#22a06b")}55;">${escapeHtml(a.icono)}</div>`
              : `<span class="ahorro-color-dot" style="background:${escapeHtml(a.color || "#22a06b")};"></span>`
          }
          <div style="min-width:0;">
            <h2 class="card-title" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(a.nombre)}</h2>
            ${a.descripcion ? `<div class="card-subtitle">${escapeHtml(a.descripcion)}</div>` : ""}
          </div>
        </div>
        <div class="row-actions">
          <button type="button" class="btn btn-ghost btn-sm" data-edit-ahorro="${a.id}" title="Editar ahorro">${ICONS.edit}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-del-ahorro="${a.id}" title="Eliminar ahorro">${ICONS.trash}</button>
        </div>
      </div>

      <div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div class="kpi-value monto" style="color:${escapeHtml(a.color || "#22a06b")};">${escapeHtml(formatearMoneda(a.monto_actual))}</div>
        ${badgeHtml}
      </div>

      ${
        tieneMeta || a.proximo_hito_titulo
          ? `
        <div class="progress-track">
          <div class="progress-fill" style="width:${pct}%;background:${escapeHtml(a.color || "#22a06b")};"></div>
        </div>
      `
          : ""
      }

      <div class="card-subtitle">${escapeHtml(subDetalle)}</div>

      <div class="hitos-strip">
        ${hitosHtml}
        <button type="button" class="btn btn-ghost btn-sm" data-add-hito="${a.id}" style="padding:3px 8px;font-size:11px;">+ Hito</button>
      </div>

      <div class="row-actions" style="margin-top:auto;padding-top:6px;flex-wrap:wrap;">
        <button type="button" class="btn btn-primary btn-sm" data-dep-ahorro="${a.id}">+ Depositar</button>
        <button type="button" class="btn btn-secondary btn-sm" data-ret-ahorro="${a.id}" ${Number(a.monto_actual) <= 0 ? "disabled" : ""}>- Retirar</button>
        <button type="button" class="btn btn-ghost btn-sm" data-hist-ahorro="${a.id}">Historial y hitos</button>
      </div>
    </article>
  `;
}

export function abrirModalMovimientoAhorro(ahorro, tipoInicial, saldoLibre, ctx, onDone) {
  let tipo = tipoInicial === "RETIRO" ? "RETIRO" : "DEPOSITO";
  const libreNum = Math.max(0, Number(saldoLibre || 0));
  const actualNum = Math.max(0, Number(ahorro.monto_actual || 0));

  ctx.openModal({
    title: `${ahorro.icono ? `${ahorro.icono} ` : ""}${ahorro.nombre}`,
    html: `
      <div class="stack-list" style="gap:14px;">
        <div class="segmented" id="mah-kind">
          <button type="button" data-kind="INGRESO" data-mov="DEPOSITO" class="${tipo === "DEPOSITO" ? "active" : ""}">+ Depositar en ahorro</button>
          <button type="button" data-kind="EGRESO" data-mov="RETIRO" class="${tipo === "RETIRO" ? "active" : ""}">- Retirar a saldo libre</button>
        </div>

        <div class="list-item">
          <span class="card-subtitle" id="mah-disp-label"></span>
          <strong class="monto" id="mah-disp-val"></strong>
        </div>

        <form id="form-mov-ahorro" class="form-grid">
          <div class="form-field full">
            <label for="mah-monto">Monto</label>
            <input id="mah-monto" type="number" step="0.01" min="0.01" class="input" placeholder="5000.00" required>
            <div class="chips-row" id="mah-atajos" style="margin-top:6px;"></div>
          </div>
          <div class="form-field full">
            <label for="mah-motivo">Motivo / Nota</label>
            <input id="mah-motivo" type="text" maxlength="255" class="input" value="${tipo === "DEPOSITO" ? "Aporte al ahorro" : "Retiro de ahorro"}" required>
          </div>
          <div class="form-field full form-actions">
            <button type="button" class="btn btn-secondary" id="btn-cancel-mah">Cancelar</button>
            <button type="submit" class="btn btn-primary" id="btn-submit-mah">Confirmar</button>
          </div>
        </form>
      </div>
    `,
    onMount: (bodyEl) => {
      const inpMonto = bodyEl.querySelector("#mah-monto");
      const inpMotivo = bodyEl.querySelector("#mah-motivo");
      const dispLbl = bodyEl.querySelector("#mah-disp-label");
      const dispVal = bodyEl.querySelector("#mah-disp-val");
      const atajosEl = bodyEl.querySelector("#mah-atajos");

      const sincronizarUI = () => {
        const baseMax = tipo === "DEPOSITO" ? libreNum : actualNum;
        dispLbl.textContent =
          tipo === "DEPOSITO"
            ? "Saldo libre disponible para asignar"
            : "Saldo guardado en este ahorro";
        dispVal.textContent = formatearMoneda(baseMax);

        if (baseMax > 0) {
          atajosEl.innerHTML = [0.1, 0.25, 0.5, 1]
            .map((p) => {
              const val = Math.max(0.01, Math.floor(baseMax * p * 100) / 100).toFixed(2);
              return `<button type="button" class="chip-btn" data-pct-val="${val}">${Math.round(p * 100)}%</button>`;
            })
            .join("");
          atajosEl.querySelectorAll("button[data-pct-val]").forEach((b) => {
            b.addEventListener("click", () => {
              inpMonto.value = b.dataset.pctVal;
            });
          });
        } else {
          atajosEl.innerHTML = `<span class="card-subtitle text-alerta">${
            tipo === "DEPOSITO"
              ? "No tenés saldo libre fuera de ahorros para depositar."
              : "Este ahorro está en $0."
          }</span>`;
        }
      };

      sincronizarUI();

      bodyEl.querySelectorAll("#mah-kind button").forEach((btn) => {
        btn.addEventListener("click", () => {
          tipo = btn.dataset.mov;
          bodyEl.querySelectorAll("#mah-kind button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          if (inpMotivo.value === "Aporte al ahorro" || inpMotivo.value === "Retiro de ahorro") {
            inpMotivo.value = tipo === "DEPOSITO" ? "Aporte al ahorro" : "Retiro de ahorro";
          }
          sincronizarUI();
        });
      });

      bodyEl.querySelector("#btn-cancel-mah").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#form-mov-ahorro").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const resp = await api.crearMovimientoAhorro(ahorro.id, {
            tipo,
            monto: inpMonto.value,
            motivo: inpMotivo.value.trim(),
          });
          ctx.closeModal();
          if (resp.hitos_recien_alcanzados && resp.hitos_recien_alcanzados.length > 0) {
            ctx.toast(
              `Hito alcanzado: ${resp.hitos_recien_alcanzados.join(", ")}`,
              "success"
            );
          } else {
            ctx.toast(
              tipo === "DEPOSITO" ? "Depósito agregado al ahorro." : "Retiro realizado a tu saldo libre.",
              "success"
            );
          }
          if (typeof onDone === "function") await onDone();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

function abrirModalFormAhorro(existente, saldoLibre, ctx, onDone) {
  const esEdicion = Boolean(existente);
  let tieneMeta = esEdicion ? Boolean(existente.tiene_meta) : true;
  let iconoSel = esEdicion ? (existente.icono || "") : "";

  ctx.openModal({
    title: esEdicion ? `Editar ahorro: ${existente.nombre}` : "Nuevo Ahorro",
    html: `
      <form id="form-ahorro" class="form-grid">
        <div class="form-field full">
          <label for="ah-nombre">Nombre</label>
          <input id="ah-nombre" type="text" maxlength="100" class="input" value="${escapeHtml(existente?.nombre || "")}" placeholder="Ej. Fondo de emergencia o Viaje" required>
        </div>

        <div class="form-field full">
          <label for="ah-desc">Descripción breve (opcional)</label>
          <input id="ah-desc" type="text" maxlength="255" class="input" value="${escapeHtml(existente?.descripcion || "")}" placeholder="Ej. Colchón de 6 meses">
        </div>

        <div class="form-field full">
          <label>Modalidad del ahorro</label>
          <div class="segmented" style="grid-template-columns:1fr 1fr;" id="ah-modo">
            <button type="button" data-kind="TRANSFERENCIA" data-meta="1" class="${tieneMeta ? "active" : ""}">Con meta de monto</button>
            <button type="button" data-kind="INGRESO" data-meta="0" class="${!tieneMeta ? "active" : ""}">Sin meta (por hitos)</button>
          </div>
        </div>

        <div class="form-field" id="ah-meta-wrap">
          <label for="ah-meta">Monto objetivo (meta)</label>
          <input id="ah-meta" type="number" step="0.01" min="0.01" class="input" value="${escapeHtml(existente?.monto_objetivo || "")}" placeholder="500000.00">
        </div>

        ${
          !esEdicion
            ? `
          <div class="form-field">
            <label for="ah-dep-ini">Depósito inicial (libre: ${escapeHtml(formatearMoneda(saldoLibre))})</label>
            <input id="ah-dep-ini" type="number" step="0.01" min="0" class="input" value="0.00">
          </div>
        `
            : ""
        }

        <div class="form-field">
          <label for="ah-color">Color de tarjeta</label>
          <input id="ah-color" type="color" class="input" style="height:40px;padding:4px;" value="${escapeHtml(existente?.color || "#22a06b")}">
        </div>

        <div class="form-field">
          <label for="ah-icono">Símbolo (vacío = sin símbolo)</label>
          <input id="ah-icono" type="text" maxlength="16" class="input" value="${escapeHtml(iconoSel)}" placeholder="Opcional (ej. $)">
        </div>

        <div class="form-field full">
          <div class="emoji-picker-grid" id="ah-icono-chips">
            <button type="button" class="emoji-chip ${iconoSel === "" ? "active" : ""}" data-ico="">Sin icono</button>
            ${ICONOS_AHORRO.map(
              (ico) =>
                `<button type="button" class="emoji-chip ${iconoSel === ico ? "active" : ""}" data-ico="${ico}">${ico}</button>`
            ).join("")}
          </div>
        </div>

        ${
          !esEdicion
            ? `
          <label class="switch-row form-field full" style="cursor:pointer;">
            <div>
              <strong>Generar hitos automáticos</strong>
              <div class="card-subtitle">Crea escalones de progreso (25%/50%/75%/100% con meta, o hitos sugeridos sin meta)</div>
            </div>
            <span class="switch">
              <input type="checkbox" id="ah-auto-hitos" checked>
              <span class="switch-slider"></span>
            </span>
          </label>
        `
            : ""
        }

        <div class="form-field full form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-ah">Cancelar</button>
          <button type="submit" class="btn btn-primary">${esEdicion ? "Guardar cambios" : "Crear ahorro"}</button>
        </div>
      </form>
    `,
    onMount: (bodyEl) => {
      const metaWrap = bodyEl.querySelector("#ah-meta-wrap");
      const inpMeta = bodyEl.querySelector("#ah-meta");
      const inpIcono = bodyEl.querySelector("#ah-icono");

      const syncMeta = () => {
        metaWrap.classList.toggle("hidden", !tieneMeta);
        inpMeta.required = tieneMeta;
      };
      syncMeta();

      bodyEl.querySelectorAll("#ah-modo button").forEach((btn) => {
        btn.addEventListener("click", () => {
          tieneMeta = btn.dataset.meta === "1";
          bodyEl.querySelectorAll("#ah-modo button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          syncMeta();
        });
      });

      bodyEl.querySelectorAll("#ah-icono-chips button").forEach((btn) => {
        btn.addEventListener("click", () => {
          inpIcono.value = btn.dataset.ico || "";
          bodyEl.querySelectorAll("#ah-icono-chips button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
        });
      });

      bodyEl.querySelector("#btn-cancel-ah").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#form-ahorro").addEventListener("submit", async (e) => {
        e.preventDefault();
        const nombre = bodyEl.querySelector("#ah-nombre").value.trim();
        const descripcion = bodyEl.querySelector("#ah-desc").value.trim();
        const icono = inpIcono.value.trim();
        const color = bodyEl.querySelector("#ah-color").value;
        const montoObj = tieneMeta ? inpMeta.value : null;

        try {
          if (esEdicion) {
            await api.actualizarAhorro(existente.id, {
              nombre,
              descripcion,
              icono,
              color,
              monto_objetivo: montoObj,
              quitar_meta: !tieneMeta,
            });
            ctx.toast("Ahorro actualizado.", "success");
          } else {
            await api.crearAhorro({
              nombre,
              descripcion,
              icono,
              color,
              monto_objetivo: montoObj,
              deposito_inicial: bodyEl.querySelector("#ah-dep-ini").value || "0.00",
              generar_hitos_automaticos: Boolean(bodyEl.querySelector("#ah-auto-hitos")?.checked),
            });
            ctx.toast("Ahorro creado correctamente.", "success");
          }
          ctx.closeModal();
          if (typeof onDone === "function") await onDone();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

function abrirModalAgregarHito(ahorro, ctx, onDone) {
  ctx.openModal({
    title: `Nuevo hito en "${ahorro.nombre}"`,
    html: `
      <form id="form-hito" class="form-grid">
        <div class="form-field full">
          <label for="hi-titulo">Título del hito</label>
          <input id="hi-titulo" type="text" maxlength="100" class="input" placeholder="Ej. Primer mes cubierto" required>
        </div>
        <div class="form-field full">
          <label for="hi-monto">Monto acumulado para alcanzarlo</label>
          <input id="hi-monto" type="number" step="0.01" min="0.01" class="input" placeholder="100000.00" required>
        </div>
        <div class="form-field full form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-hi">Cancelar</button>
          <button type="submit" class="btn btn-primary">Agregar hito</button>
        </div>
      </form>
    `,
    onMount: (bodyEl) => {
      bodyEl.querySelector("#btn-cancel-hi").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#form-hito").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.crearHitoAhorro(ahorro.id, {
            titulo: bodyEl.querySelector("#hi-titulo").value.trim(),
            monto_hito: bodyEl.querySelector("#hi-monto").value,
          });
          ctx.closeModal();
          ctx.toast("Hito agregado.", "success");
          if (typeof onDone === "function") await onDone();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

function abrirModalEditarHito(ahorro, hito, ctx, onDone) {
  ctx.openModal({
    title: `Editar hito en "${ahorro.nombre}"`,
    html: `
      <form id="form-edit-hito" class="form-grid">
        <div class="form-field full">
          <label for="ehi-titulo">Título del hito</label>
          <input id="ehi-titulo" type="text" maxlength="100" class="input" value="${escapeHtml(hito.titulo)}" required>
        </div>
        <div class="form-field full">
          <label for="ehi-monto">Monto acumulado para alcanzarlo</label>
          <input id="ehi-monto" type="number" step="0.01" min="0.01" class="input" value="${escapeHtml(String(hito.monto_hito))}" required>
        </div>
        <div class="form-field full form-actions">
          <button type="button" class="btn btn-secondary" id="btn-cancel-ehi">Cancelar</button>
          <button type="submit" class="btn btn-primary">Guardar hito</button>
        </div>
      </form>
    `,
    onMount: (bodyEl) => {
      bodyEl.querySelector("#btn-cancel-ehi").addEventListener("click", ctx.closeModal);
      bodyEl.querySelector("#form-edit-hito").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.actualizarHitoAhorro(ahorro.id, hito.id, {
            titulo: bodyEl.querySelector("#ehi-titulo").value.trim(),
            monto_hito: bodyEl.querySelector("#ehi-monto").value,
          });
          ctx.closeModal();
          ctx.toast("Hito actualizado.", "success");
          if (typeof onDone === "function") await onDone();
        } catch (err) {
          ctx.toast(err.message, "error");
        }
      });
    },
  });
}

async function abrirModalHistorialYHitos(ahorro, ctx, onDone) {
  let movs = [];
  let detalle = ahorro;
  try {
    [detalle, movs] = await Promise.all([
      api.obtenerAhorro(ahorro.id),
      api.listarMovimientosAhorro(ahorro.id, { limit: 100 }),
    ]);
  } catch (err) {
    ctx.toast(err.message, "error");
    return;
  }

  const pintar = (detActual, movsActual) => {
    const hitosHtml =
      detActual.hitos.length === 0
        ? `<div class="card-subtitle">Sin hitos cargados todavía.</div>`
        : detActual.hitos
            .map(
              (h) => `
          <div class="list-item">
            <div>
              <strong>${h.alcanzado ? "✓ " : "○ "}${escapeHtml(h.titulo)}</strong>
              <div class="card-subtitle">
                Meta: <span class="monto">${escapeHtml(formatearMoneda(h.monto_hito))}</span>
                ${h.alcanzado_en ? ` · Logrado ${escapeHtml(formatearFechaHoraLocal(h.alcanzado_en))}` : ""}
              </div>
            </div>
            <div class="row-actions">
              <button type="button" class="btn btn-secondary btn-sm" data-edit-hito="${h.id}" title="Editar hito">${ICONS.edit}</button>
              <button type="button" class="btn btn-danger btn-sm" data-del-hito="${h.id}" title="Eliminar hito">${ICONS.close}</button>
            </div>
          </div>
        `
            )
            .join("");

    const movsHtml =
      movsActual.length === 0
        ? `<div class="card-subtitle">Sin movimientos registrados aún.</div>`
        : movsActual
            .map((m) => {
              const esDep = m.tipo === "DEPOSITO";
              const cls = esDep ? "text-ingreso" : m.tipo === "USO_GASTO" ? "text-alerta" : "text-egreso";
              const signo = esDep ? "+" : "-";
              const badge =
                m.tipo === "DEPOSITO"
                  ? "Depósito"
                  : m.tipo === "USO_GASTO"
                  ? "Usado p/ gasto"
                  : "Retiro";
              return `
          <div class="list-item">
            <div style="min-width:0;">
              <strong>${escapeHtml(m.motivo)}</strong>
              <div class="card-subtitle">${escapeHtml(badge)} · ${escapeHtml(formatearFechaHoraLocal(m.fecha))}</div>
            </div>
            <strong class="monto ${cls}">${signo}${escapeHtml(formatearMoneda(m.monto))}</strong>
          </div>
        `;
            })
            .join("");

    return `
      <div class="stack-list" style="gap:16px;">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <strong>Hitos (${detActual.hitos_alcanzados}/${detActual.hitos_totales})</strong>
            <button type="button" class="btn btn-primary btn-sm" id="btn-hist-add-hito">+ Nuevo Hito</button>
          </div>
          <div class="stack-list">${hitosHtml}</div>
        </div>

        <div>
          <strong style="display:block;margin-bottom:8px;">Historial de movimientos (${movsActual.length})</strong>
          <div class="stack-list" style="max-height:240px;overflow-y:auto;">${movsHtml}</div>
        </div>

        <div class="form-actions">
          <button type="button" class="btn btn-primary" id="btn-cerrar-hist-ah">Cerrar</button>
        </div>
      </div>
    `;
  };

  ctx.openModal({
    title: `Detalle: ${detalle.nombre}`,
    html: pintar(detalle, movs),
    onMount: (bodyEl) => {
      const enlazar = (detActual) => {
        bodyEl.querySelector("#btn-cerrar-hist-ah")?.addEventListener("click", ctx.closeModal);
        bodyEl.querySelector("#btn-hist-add-hito")?.addEventListener("click", () => {
          abrirModalAgregarHito(detActual, ctx, onDone);
        });
        bodyEl.querySelectorAll("[data-edit-hito]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const h = (detActual.hitos || []).find((x) => x.id === Number(btn.dataset.editHito));
            if (h) abrirModalEditarHito(detActual, h, ctx, onDone);
          });
        });
        bodyEl.querySelectorAll("[data-del-hito]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            try {
              const nuevoDet = await api.eliminarHitoAhorro(detActual.id, Number(btn.dataset.delHito));
              ctx.toast("Hito eliminado.", "info");
              bodyEl.innerHTML = pintar(nuevoDet, movs);
              enlazar(nuevoDet);
              if (typeof onDone === "function") await onDone();
            } catch (err) {
              ctx.toast(err.message, "error");
            }
          });
        });
      };
      enlazar(detalle);
    },
  });
}

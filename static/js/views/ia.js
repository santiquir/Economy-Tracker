// static/js/views/ia.js
import { api } from "/static/js/api.js";
import {
  escapeHtml,
  formatearFechaHoraLocal,
  formatearMesLegible,
  renderSafeMarkdown,
} from "/static/js/format.js";

const ETIQUETA_ESTADO = {
  lista: { texto: "Lista para analizar", cls: "badge-ingreso" },
  desactivada: { texto: "Desactivada", cls: "badge-neutral" },
  sin_configurar: { texto: "Falta IA_API_KEY", cls: "badge-alerta" },
  bloqueada_entorno: { texto: "Bloqueada por entorno", cls: "badge-egreso" },
};

export async function renderIA(container, ctx) {
  const { state } = ctx;
  const renderId = container.dataset.renderId || "";
  container.innerHTML = `<div class="loading-box">Verificando estado del Asistente IA...</div>`;

  let estado;
  try {
    estado = await api.estadoIA();
    if (container.dataset.renderId !== renderId) return;
    state.estadoIA = estado;
    ctx.actualizarIndicadorIA();
  } catch (err) {
    if (container.dataset.renderId !== renderId) return;
    container.innerHTML = `<div class="card empty-state text-egreso">${escapeHtml(err.message)}</div>`;
    return;
  }

  const badgeInfo = ETIQUETA_ESTADO[estado.estado] || {
    texto: estado.estado,
    cls: "badge-neutral",
  };
  const mesAnalisisInicial = state.mesSeleccionado;

  container.innerHTML = `
    <div class="view-header">
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
        <span class="badge ${badgeInfo.cls}">${escapeHtml(badgeInfo.texto)}</span>
        <span class="badge ${estado.prompt_base_cargado ? "badge-accent" : "badge-neutral"}"
              title="${escapeHtml(estado.ruta_prompt_base)}">
          ${estado.prompt_base_cargado ? "Biblia .md activa" : "Prompt respaldo"}
        </span>
        <span class="card-subtitle">${escapeHtml(estado.proveedor)} / ${escapeHtml(estado.modelo)}</span>
      </div>
      <button type="button" class="btn btn-secondary" id="btn-ir-config-ia">⚙️ Configurar IA</button>
    </div>

    <section class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Analista Financiero IA</h2>
          <span class="card-subtitle">${escapeHtml(estado.detalle)}</span>
        </div>
      </div>

      <form id="form-ia-analizar" style="display:flex;flex-direction:column;gap:12px;">
        <div class="form-grid">
          <div class="form-field">
            <label for="ia-mes">Mes a analizar</label>
            <input id="ia-mes" type="month" class="input" min="1900-01" max="2999-12" value="${escapeHtml(mesAnalisisInicial)}" required>
          </div>
          <div class="form-field">
            <label>Estado operativo</label>
            <input type="text" class="input" value="${escapeHtml(badgeInfo.texto)}" disabled>
          </div>
        </div>

        <div class="chips-row" id="ia-chips">
          <button type="button" class="chip-btn" data-q="">Diagnóstico general del mes</button>
          <button type="button" class="chip-btn" data-q="¿En qué categorías gasté más y dónde puedo recortar este mes?">¿Dónde recortar gastos?</button>
          <button type="button" class="chip-btn" data-q="Evaluá el cumplimiento de mis presupuestos y mi tasa de ahorro frente al mes anterior.">Revisar presupuestos y ahorro</button>
          <button type="button" class="chip-btn" data-q="Analizá mis metas e hitos de ahorro, mi saldo libre disponible y si estoy tocando ahorros para gastos.">Estado de mis ahorros e hitos</button>
        </div>

        <div class="form-field">
          <label for="ia-consulta">Consulta (opcional — vacío ejecuta diagnóstico completo)</label>
          <textarea id="ia-consulta" class="input" maxlength="2000" placeholder="Ej. ¿Cómo viene mi ahorro este mes comparado con el anterior?"></textarea>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <span class="card-subtitle">Se envían únicamente agregados verificados del Dashboard + tu contexto personal.</span>
          <button type="submit" class="btn btn-ia" id="btn-ia-enviar" ${estado.disponible ? "" : "disabled"}>
            ✦ Analizar con IA
          </button>
        </div>
      </form>
    </section>

    <section class="card">
      <div class="card-header" style="margin-bottom:10px;">
        <h3 class="card-title">Resultados de la sesión</h3>
        ${
          state.historialIA.length > 0
            ? `<button type="button" class="btn btn-ghost btn-sm" id="btn-ia-limpiar-hist">Limpiar historial</button>`
            : ""
        }
      </div>
      <div id="ia-historial" class="stack-list"></div>
    </section>
  `;

  container.querySelector("#btn-ir-config-ia").addEventListener("click", () => {
    ctx.irAAjustes("ia");
  });

  const historialEl = container.querySelector("#ia-historial");
  const pintarHistorial = () => {
    if (state.historialIA.length === 0) {
      historialEl.innerHTML = `<div class="empty-state">Todavía no generaste análisis en esta sesión.</div>`;
      return;
    }
    historialEl.innerHTML = state.historialIA
      .map(
        (item) => `
        <article class="ia-response-card">
          <div class="ia-response-meta">
            <span><strong>${escapeHtml(formatearMesLegible(item.mes_anio))}</strong> · ${escapeHtml(item.proveedor)} (${escapeHtml(item.modelo)})</span>
            <span>${escapeHtml(formatearFechaHoraLocal(item.generado_en))}</span>
          </div>
          ${
            item.consulta
              ? `<p style="margin:0 0 8px;"><strong>Consulta:</strong> ${escapeHtml(item.consulta)}</p>`
              : ""
          }
          <div class="markdown-body">${renderSafeMarkdown(item.analisis)}</div>
        </article>
      `
      )
      .join("");
  };
  pintarHistorial();

  container.querySelector("#btn-ia-limpiar-hist")?.addEventListener("click", () => {
    state.historialIA = [];
    renderIA(container, ctx);
  });

  const textareaConsulta = container.querySelector("#ia-consulta");
  container.querySelectorAll("#ia-chips button").forEach((btn) => {
    btn.addEventListener("click", () => {
      textareaConsulta.value = btn.dataset.q || "";
      textareaConsulta.focus();
    });
  });

  const formAnalizar = container.querySelector("#form-ia-analizar");
  const btnEnviar = container.querySelector("#btn-ia-enviar");
  const ejecutarAnalisis = async () => {
    const mes = container.querySelector("#ia-mes").value || state.mesSeleccionado;
    const consulta = textareaConsulta.value.trim();
    btnEnviar.disabled = true;
    btnEnviar.textContent = "Analizando...";

    try {
      const resp = await api.analizarIA({
        mes_anio: mes,
        consulta: consulta || null,
      });
      state.historialIA.unshift(resp);
      pintarHistorial();
      ctx.toast("Análisis financiero generado.", "success");
    } catch (err) {
      ctx.toast(err.message, "error");
    } finally {
      btnEnviar.disabled = !state.estadoIA?.disponible;
      btnEnviar.textContent = "✦ Analizar con IA";
    }
  };

  formAnalizar.addEventListener("submit", (e) => {
    e.preventDefault();
    ejecutarAnalisis();
  });

  if (state.pendienteAnalisisDesdeDashboard) {
    state.pendienteAnalisisDesdeDashboard = false;
    if (estado.disponible) {
      await ejecutarAnalisis();
    }
  }
}

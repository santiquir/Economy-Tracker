// static/js/charts.js
import { escapeHtml, formatearMesLegible, formatearMonedaCorta, formatearPorcentaje } from "/static/js/format.js";

const PALETA_DONA = [
  "#3b82f6",
  "#10b981",
  "#f43f5e",
  "#f59e0b",
  "#8b5cf6",
  "#06b6d4",
  "#ec4899",
  "#84cc16",
];

export function colorPorIndice(idx) {
  return PALETA_DONA[idx % PALETA_DONA.length];
}

let tooltipDismissBound = false;

function showTooltip(el, ev, tooltip) {
  let lines = [];
  try {
    lines = JSON.parse(el.dataset.tooltipLines || "[]");
  } catch {
    lines = [];
  }
  tooltip.replaceChildren();
  lines.forEach((item, idx) => {
    const row = document.createElement("div");
    if (idx === 0) {
      const strong = document.createElement("strong");
      strong.textContent = item.text || "";
      row.appendChild(strong);
    } else {
      if (item.cls) row.className = item.cls;
      row.textContent = item.text || "";
    }
    tooltip.appendChild(row);
  });
  tooltip.classList.remove("hidden");
  moveTooltip(ev, tooltip);
}

function attachChartTooltips(container) {
  const tooltip = document.getElementById("chart-tooltip");
  if (!tooltip) return;

  if (!tooltipDismissBound) {
    tooltipDismissBound = true;
    document.addEventListener("click", () => {
      tooltip.classList.add("hidden");
    });
  }

  const targets = container.querySelectorAll("[data-tooltip-lines]");
  for (const el of targets) {
    el.addEventListener("mouseenter", (ev) => showTooltip(el, ev, tooltip));
    el.addEventListener("mousemove", (ev) => moveTooltip(ev, tooltip));
    el.addEventListener("mouseleave", () => {
      tooltip.classList.add("hidden");
    });
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      showTooltip(el, ev, tooltip);
    });
  }
}

function moveTooltip(ev, tooltip) {
  const offset = 14;
  let left = ev.clientX + offset;
  let top = ev.clientY + offset;
  const rect = tooltip.getBoundingClientRect();
  if (left + rect.width > window.innerWidth - 10) {
    left = ev.clientX - rect.width - offset;
  }
  if (top + rect.height > window.innerHeight - 10) {
    top = ev.clientY - rect.height - offset;
  }
  tooltip.style.left = `${Math.max(8, left)}px`;
  tooltip.style.top = `${Math.max(8, top)}px`;
}

export function renderGraficoEvolucion(container, serie, formatearMoneda) {
  if (!serie || serie.length === 0) {
    container.innerHTML = `<div class="empty-state">Sin datos históricos disponibles.</div>`;
    return;
  }

  const width = 680;
  const height = 250;
  const padL = 62;
  const padR = 26;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxVal = Math.max(
    1,
    ...serie.flatMap((d) => [Number(d.ingresos || 0), Number(d.egresos || 0)])
  );
  const allZero = serie.every(
    (d) => Number(d.ingresos || 0) === 0 && Number(d.egresos || 0) === 0
  );

  const gridLines = [];
  for (let i = 0; i <= 4; i++) {
    const ratio = i / 4;
    const y = padT + plotH - ratio * plotH;
    const val = maxVal * ratio;
    gridLines.push(`
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${width - padR}" y2="${y.toFixed(1)}"
            stroke="var(--border)" stroke-dasharray="${i === 0 ? "none" : "4 4"}" stroke-width="1" />
      <text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end"
            font-size="11" fill="var(--text-muted)" class="tabular">${escapeHtml(formatearMonedaCorta(val))}</text>
    `);
  }

  const groupW = plotW / serie.length;
  const barW = Math.max(6, Math.min(22, groupW * 0.3));
  const gap = Math.max(2, barW * 0.25);

  const bars = serie.map((d, idx) => {
    const ing = Number(d.ingresos || 0);
    const egr = Number(d.egresos || 0);
    const bal = Number(d.balance_neto || 0);
    const hIng = (ing / maxVal) * plotH;
    const hEgr = (egr / maxVal) * plotH;
    const cx = padL + groupW * idx + groupW / 2;
    const xIng = cx - barW - gap / 2;
    const xEgr = cx + gap / 2;
    const yIng = padT + plotH - hIng;
    const yEgr = padT + plotH - hEgr;

    const mesTexto = formatearMesLegible(d.mes_anio);
    const tooltipLines = [
      { text: mesTexto },
      { text: `Ingresos: ${formatearMoneda(ing)}`, cls: "text-ingreso" },
      { text: `Egresos: ${formatearMoneda(egr)}`, cls: "text-egreso" },
      { text: `Balance: ${formatearMoneda(bal)}` },
    ];
    if (d.tasa_ahorro_porcentaje !== null) {
      tooltipLines.push({
        text: `Tasa ahorro: ${formatearPorcentaje(d.tasa_ahorro_porcentaje)}`,
      });
    }

    const maxEtiquetas = 7;
    const step = Math.max(1, Math.ceil(serie.length / maxEtiquetas));
    const showLabel = idx === serie.length - 1 || (serie.length - 1 - idx) % step === 0;
    return `
      <g class="evol-group" data-tooltip-lines="${escapeHtml(JSON.stringify(tooltipLines))}" style="cursor:pointer">
        <rect x="${(padL + groupW * idx).toFixed(1)}" y="${padT}" width="${groupW.toFixed(1)}" height="${plotH}"
              fill="transparent" />
        <rect x="${xIng.toFixed(1)}" y="${yIng.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(0, hIng).toFixed(1)}"
              rx="3" fill="var(--ingreso)" />
        <rect x="${xEgr.toFixed(1)}" y="${yEgr.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(0, hEgr).toFixed(1)}"
              rx="3" fill="var(--egreso)" />
        ${
          showLabel
            ? `<text x="${cx.toFixed(1)}" y="${height - 10}" text-anchor="middle" font-size="11" fill="var(--text-secondary)">${escapeHtml(mesTexto)}</text>`
            : ""
        }
      </g>
    `;
  });

  const emptyOverlay = allZero
    ? `<text x="${padL + plotW / 2}" y="${padT + plotH / 2}" text-anchor="middle" font-size="13" fill="var(--text-muted)">Sin movimientos registrados en el período</text>`
    : "";

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img" aria-label="Evolución mensual de ingresos y egresos">
      ${gridLines.join("")}
      ${bars.join("")}
      ${emptyOverlay}
    </svg>
  `;
  attachChartTooltips(container);
}

export function renderGraficoDona(container, items, totalTexto, formatearMoneda) {
  const validItems = (items || []).filter((i) => Number(i.monto) > 0);
  const r = 74;
  const cx = 100;
  const cy = 100;
  const circ = 2 * Math.PI * r;

  if (validItems.length === 0) {
    container.innerHTML = `
      <div class="donut-wrap">
        <svg viewBox="0 0 200 200" class="chart-svg" role="img" aria-label="Sin datos">
          <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="var(--border)" stroke-width="26" />
          <text x="${cx}" y="${cy + 4}" text-anchor="middle" font-size="13" fill="var(--text-muted)">Sin datos</text>
        </svg>
        <div class="empty-state">No hay movimientos para graficar en este período.</div>
      </div>
    `;
    return;
  }

  const totalNum = validItems.reduce((acc, i) => acc + Number(i.monto), 0);
  let offsetAcum = 0;

  const segments = validItems.map((item, idx) => {
    const color = item.color || colorPorIndice(idx);
    const frac = totalNum > 0 ? Number(item.monto) / totalNum : 0;
    const len = frac * circ;
    const dashArray = `${len.toFixed(2)} ${(circ - len).toFixed(2)}`;
    const dashOffset = (-offsetAcum).toFixed(2);
    offsetAcum += len;

    const tooltipLines = [
      { text: item.etiqueta },
      { text: `${formatearMoneda(item.monto)} (${formatearPorcentaje(item.porcentaje)})` },
    ];

    return `
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none"
              stroke="${escapeHtml(color)}" stroke-width="26"
              stroke-dasharray="${dashArray}" stroke-dashoffset="${dashOffset}"
              transform="rotate(-90 ${cx} ${cy})"
              data-tooltip-lines="${escapeHtml(JSON.stringify(tooltipLines))}" style="cursor:pointer" />
    `;
  });

  const legend = validItems
    .map((item, idx) => {
      const color = item.color || colorPorIndice(idx);
      return `
        <div class="legend-item">
          <div class="legend-left">
            <span class="legend-swatch" style="background:${escapeHtml(color)}"></span>
            <span class="legend-name" title="${escapeHtml(item.etiqueta)}">${escapeHtml(item.etiqueta)}</span>
          </div>
          <span class="tabular text-muted">${escapeHtml(formatearMoneda(item.monto))} (${escapeHtml(formatearPorcentaje(item.porcentaje))})</span>
        </div>
      `;
    })
    .join("");

  container.innerHTML = `
    <div class="donut-wrap">
      <svg viewBox="0 0 200 200" class="chart-svg" role="img" aria-label="Distribución porcentual">
        <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="var(--bg-elevated)" stroke-width="26" />
        ${segments.join("")}
        <text x="${cx}" y="${cy - 4}" text-anchor="middle" font-size="11" fill="var(--text-muted)">Total</text>
        <text x="${cx}" y="${cy + 14}" text-anchor="middle" font-size="13" font-weight="700" fill="var(--text-primary)" class="tabular">${escapeHtml(totalTexto)}</text>
      </svg>
      <div class="donut-legend">${legend}</div>
    </div>
  `;
  attachChartTooltips(container);
}

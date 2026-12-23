// static/js/format.js

const STORAGE_CURRENCY_KEY = "et_moneda";
const MONEDAS_VALIDAS = new Set(["ARS", "USD", "EUR"]);
const SIMBOLOS_MONEDA = { ARS: "$", USD: "US$", EUR: "€", BRL: "R$", CLP: "CLP$", UYU: "$U" };

export const MONEDAS_CUENTA = [
  { codigo: "ARS", etiqueta: "ARS ($) — Peso argentino" },
  { codigo: "USD", etiqueta: "USD (US$) — Dólar estadounidense" },
  { codigo: "EUR", etiqueta: "EUR (€) — Euro" },
  { codigo: "BRL", etiqueta: "BRL (R$) — Real brasileño" },
  { codigo: "CLP", etiqueta: "CLP (CLP$) — Peso chileno" },
  { codigo: "UYU", etiqueta: "UYU ($U) — Peso uruguayo" },
];

export const REFERENCIAS_COTIZACION_USD = [
  { codigo: "blue", etiqueta: "Dólar Blue" },
  { codigo: "tarjeta", etiqueta: "Dólar Tarjeta (Steam / exterior)" },
  { codigo: "bolsa", etiqueta: "Dólar MEP (Bolsa)" },
  { codigo: "oficial", etiqueta: "Dólar Oficial" },
  { codigo: "cripto", etiqueta: "Dólar Cripto" },
  { codigo: "contadoconliqui", etiqueta: "Dólar CCL" },
  { codigo: "mayorista", etiqueta: "Dólar Mayorista" },
];

export function etiquetaReferenciaCotizacion(moneda = "ARS", referencia = null) {
  const m = String(moneda || "ARS").toUpperCase();
  if (m === "ARS") return "Peso argentino";
  if (m === "USD") {
    const ref = String(referencia || "blue").toLowerCase();
    const encontrada = REFERENCIAS_COTIZACION_USD.find((r) => r.codigo === ref);
    return encontrada ? encontrada.etiqueta : `Dólar (${ref})`;
  }
  return "Oficial DolarApi";
}

export function formatearMontoCuenta(valor, codigoMoneda = "ARS") {
  return formatearMonedaCodigo(valor, codigoMoneda, { respetarPrivacidad: true });
}

let privacidadActiva = false;

export function getPrivacidad() {
  return privacidadActiva;
}

export function setPrivacidad(activa) {
  privacidadActiva = Boolean(activa);
}

export function escapeHtml(valor) {
  if (valor === null || valor === undefined) return "";
  return String(valor)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>");
}

export function renderSafeMarkdown(md) {
  const safe = escapeHtml(md || "");
  const lines = safe.split(/\r?\n/);
  const html = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      html.push("</ul>");
      inUl = false;
    }
    if (inOl) {
      html.push("</ol>");
      inOl = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      closeLists();
      continue;
    }

    const hMatch = line.match(/^(#{1,3})\s+(.+)$/);
    if (hMatch) {
      closeLists();
      const level = hMatch[1].length;
      html.push(`<h${level}>${formatInlineMarkdown(hMatch[2])}</h${level}>`);
      continue;
    }

    const ulMatch = line.match(/^[-*]\s+(.+)$/);
    if (ulMatch) {
      if (inOl) {
        html.push("</ol>");
        inOl = false;
      }
      if (!inUl) {
        html.push("<ul>");
        inUl = true;
      }
      html.push(`<li>${formatInlineMarkdown(ulMatch[1])}</li>`);
      continue;
    }

    const olMatch = line.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inUl) {
        html.push("</ul>");
        inUl = false;
      }
      if (!inOl) {
        html.push("<ol>");
        inOl = true;
      }
      html.push(`<li>${formatInlineMarkdown(olMatch[1])}</li>`);
      continue;
    }

    closeLists();
    html.push(`<p>${formatInlineMarkdown(line)}</p>`);
  }

  closeLists();
  return html.join("\n");
}

export function getMoneda() {
  const saved = localStorage.getItem(STORAGE_CURRENCY_KEY);
  return saved && MONEDAS_VALIDAS.has(saved) ? saved : "ARS";
}

export function setMoneda(codigo) {
  if (MONEDAS_VALIDAS.has(codigo)) {
    localStorage.setItem(STORAGE_CURRENCY_KEY, codigo);
  }
}

export function formatearMoneda(valor) {
  const currency = getMoneda();
  if (privacidadActiva) {
    return `${SIMBOLOS_MONEDA[currency] || "$"} ••••••`;
  }
  const num = Number(valor ?? 0);
  return new Intl.NumberFormat("es-AR", {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number.isFinite(num) ? num : 0);
}

export function formatearMonedaCodigo(
  valor,
  codigoMoneda = "ARS",
  { respetarPrivacidad = false } = {}
) {
  const code = String(codigoMoneda || "ARS").toUpperCase();
  if (respetarPrivacidad && privacidadActiva) {
    return `${SIMBOLOS_MONEDA[code] || code} ••••••`;
  }
  if (valor === null || valor === undefined || valor === "") {
    return "—";
  }
  const num = Number(valor);
  if (!Number.isFinite(num)) {
    return "—";
  }
  try {
    return new Intl.NumberFormat("es-AR", {
      style: "currency",
      currency: code,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(num);
  } catch {
    return `${SIMBOLOS_MONEDA[code] || code} ${num.toFixed(2)}`;
  }
}

export function formatearMonedaCorta(valor) {
  if (privacidadActiva) return "•••";
  const num = Number(valor ?? 0);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  const signo = num < 0 ? "-" : "";
  if (abs >= 1_000_000) return `${signo}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${signo}${(abs / 1_000).toFixed(1)}k`;
  return `${signo}${abs.toFixed(0)}`;
}

export function formatearPorcentaje(valor, conSigno = false) {
  if (valor === null || valor === undefined) return "—";
  const num = Number(valor);
  if (!Number.isFinite(num)) return "—";
  const texto = `${num.toFixed(2).replace(".", ",")}%`;
  if (conSigno && num > 0) return `+${texto}`;
  return texto;
}

export function mesActualUTC() {
  return new Date().toISOString().slice(0, 7);
}

export function desplazarMes(mesAnio, deltaMeses) {
  const [anioStr, mesStr] = mesAnio.split("-");
  const anio = Number(anioStr);
  const mes = Number(mesStr);
  const total = anio * 12 + (mes - 1) + deltaMeses;
  const nuevoAnio = Math.floor(total / 12);
  const nuevoMes = ((total % 12) + 12) % 12 + 1;
  return `${String(nuevoAnio).padStart(4, "0")}-${String(nuevoMes).padStart(2, "0")}`;
}

export function formatearMesLegible(mesAnio) {
  if (!mesAnio || !mesAnio.includes("-")) return mesAnio || "";
  const [anio, mes] = mesAnio.split("-").map(Number);
  const d = new Date(Date.UTC(anio, mes - 1, 1));
  return new Intl.DateTimeFormat("es-AR", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(d);
}

export function formatearFechaHoraLocal(isoUtc) {
  if (!isoUtc) return "";
  const d = new Date(isoUtc);
  if (Number.isNaN(d.getTime())) return String(isoUtc);
  return new Intl.DateTimeFormat("es-AR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

function dateToLocalInput(d) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function ahoraParaInputLocal() {
  return dateToLocalInput(new Date());
}

export function isoUtcParaInputLocal(isoUtc) {
  if (!isoUtc) return ahoraParaInputLocal();
  const d = new Date(isoUtc);
  if (Number.isNaN(d.getTime())) return ahoraParaInputLocal();
  return dateToLocalInput(d);
}

export function inputLocalAIsoUtc(val) {
  if (!val) return null;
  const d = new Date(val);
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString();
}

export function descargarCSV(nombreArchivo, columnas, filas) {
  const escapeCell = (val) => {
    const str = val === null || val === undefined ? "" : String(val);
    return `"${str.replace(/"/g, '""')}"`;
  };
  const header = columnas.map(escapeCell).join(",");
  const body = filas.map((fila) => fila.map(escapeCell).join(",")).join("\r\n");
  const csv = `\uFEFF${header}\r\n${body}`;
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombreArchivo;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

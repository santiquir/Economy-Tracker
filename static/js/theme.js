// static/js/theme.js
import { setMoneda, setPrivacidad } from "/static/js/format.js";

export const FUENTES_UI = {
  moderna: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
  tecnologica: '"JetBrains Mono", "Fira Code", "SF Mono", Consolas, ui-monospace, monospace',
  editorial: 'Georgia, Cambria, "Times New Roman", Times, serif',
  geometrica: '"Trebuchet MS", "Avenir Next", "Segoe UI", system-ui, sans-serif',
};

export const PRESETS_UI = {
  moderno: {
    nombre: "Fintech Moderno",
    descripcion: "Equilibrado, tarjetas definidas y sombras suaves",
    colores_oscuro: {
      bg_app: "#0f141c",
      bg_sidebar: "#121822",
      bg_surface: "#161d27",
      bg_elevated: "#1e2736",
      border: "#2a3649",
      text_primary: "#e6edf7",
      text_secondary: "#93a4bc",
      accent: "#3b82f6",
      btn_secondary_bg: "#1e2736",
      btn_secondary_text: "#e6edf7",
      ingreso: "#10b981",
      egreso: "#f43f5e",
      alerta: "#f59e0b",
    },
    colores_claro: {
      bg_app: "#e9eef5",
      bg_sidebar: "#ffffff",
      bg_surface: "#ffffff",
      bg_elevated: "#eef2f7",
      border: "#b0bfd4",
      text_primary: "#0f172a",
      text_secondary: "#475569",
      accent: "#2563eb",
      btn_secondary_bg: "#eef2f7",
      btn_secondary_text: "#0f172a",
      ingreso: "#059669",
      egreso: "#e11d48",
      alerta: "#d97706",
    },
    estilo: {
      sombras: "suave",
      radio_bordes: 12,
      fuente: "moderna",
      tamano_fuente: 14,
      tarjetas_opacidad: 100,
      tarjetas_blur: 0,
      fondo_velo_opacidad: 65,
    },
  },
  tecnologico: {
    nombre: "Tecnológico Cyber",
    descripcion: "Estética tech con tipografía mono, cristal y glow neón",
    colores_oscuro: {
      bg_app: "#060a12",
      bg_sidebar: "#09101d",
      bg_surface: "#0d1626",
      bg_elevated: "#132036",
      border: "#1e3a5f",
      text_primary: "#e2f1ff",
      text_secondary: "#7fa6cc",
      accent: "#06b6d4",
      btn_secondary_bg: "#132036",
      btn_secondary_text: "#67e8f9",
      ingreso: "#22c55e",
      egreso: "#fb7185",
      alerta: "#eab308",
    },
    colores_claro: {
      bg_app: "#e6f0f8",
      bg_sidebar: "#f7fbff",
      bg_surface: "#ffffff",
      bg_elevated: "#dfeef9",
      border: "#8fb9d8",
      text_primary: "#082032",
      text_secondary: "#3b5f7a",
      accent: "#0284c7",
      btn_secondary_bg: "#e0f2fe",
      btn_secondary_text: "#0369a1",
      ingreso: "#16a34a",
      egreso: "#e11d48",
      alerta: "#d97706",
    },
    estilo: {
      sombras: "glow",
      radio_bordes: 10,
      fuente: "tecnologica",
      tamano_fuente: 14,
      tarjetas_opacidad: 86,
      tarjetas_blur: 12,
      fondo_velo_opacidad: 70,
    },
  },
  minimalista: {
    nombre: "Minimalista Puro",
    descripcion: "Líneas rectas, sin sombras y paleta sobria de alto contraste",
    colores_oscuro: {
      bg_app: "#111111",
      bg_sidebar: "#141414",
      bg_surface: "#181818",
      bg_elevated: "#222222",
      border: "#303030",
      text_primary: "#f5f5f5",
      text_secondary: "#a3a3a3",
      accent: "#e5e5e5",
      btn_secondary_bg: "#222222",
      btn_secondary_text: "#f5f5f5",
      ingreso: "#34d399",
      egreso: "#fb7185",
      alerta: "#fbbf24",
    },
    colores_claro: {
      bg_app: "#f1f3f5",
      bg_sidebar: "#ffffff",
      bg_surface: "#ffffff",
      bg_elevated: "#eaedf1",
      border: "#b5bcc7",
      text_primary: "#111827",
      text_secondary: "#6b7280",
      accent: "#111827",
      btn_secondary_bg: "#eaedf1",
      btn_secondary_text: "#111827",
      ingreso: "#059669",
      egreso: "#dc2626",
      alerta: "#d97706",
    },
    estilo: {
      sombras: "ninguna",
      radio_bordes: 2,
      fuente: "moderna",
      tamano_fuente: 14,
      tarjetas_opacidad: 100,
      tarjetas_blur: 0,
      fondo_velo_opacidad: 75,
    },
  },
};

const HEX_RE = /^#[0-9a-fA-F]{6}$/;
const MEDIA_INTERNA_RE = /^\/preferencias\/media\/(logo|fondo)\.(png|jpg|webp|gif)(\?v=\d+)?$/;

export function esHexValido(hex) {
  return typeof hex === "string" && HEX_RE.test(hex);
}

export function validarUrlMediaCliente(url) {
  if (typeof url !== "string") return null;
  const limpia = url.trim();
  if (!limpia) return null;
  if (MEDIA_INTERNA_RE.test(limpia)) return limpia;
  if (/['"();\\{}\s]/.test(limpia)) return null;
  try {
    const parsed = new URL(limpia);
    if ((parsed.protocol === "http:" || parsed.protocol === "https:") && parsed.host) {
      return limpia;
    }
  } catch {
    return null;
  }
  return null;
}

function hexToRgb(hex) {
  const clean = String(hex || "#3b82f6").replace("#", "");
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return { r: 59, g: 130, b: 246 };
  return {
    r: parseInt(clean.slice(0, 2), 16),
    g: parseInt(clean.slice(2, 4), 16),
    b: parseInt(clean.slice(4, 6), 16),
  };
}

function rgba(hex, alpha) {
  const { r, g, b } = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function mezclarHex(hexA, hexB, pesoB) {
  const a = hexToRgb(hexA);
  const b = hexToRgb(hexB);
  const pA = 1 - pesoB;
  const comp = (va, vb) =>
    Math.round(Math.min(255, Math.max(0, va * pA + vb * pesoB)))
      .toString(16)
      .padStart(2, "0");
  return `#${comp(a.r, b.r)}${comp(a.g, b.g)}${comp(a.b, b.b)}`;
}

export function contrasteHex(hex) {
  const { r, g, b } = hexToRgb(hex);
  const toLinear = (c) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  };
  const lum = 0.2126 * toLinear(r) + 0.7152 * toLinear(g) + 0.0722 * toLinear(b);
  return lum > 0.36 ? "#0f172a" : "#ffffff";
}

function renderLogoContenedor(el, marca) {
  if (!el) return;
  el.replaceChildren();
  const logoUrl = validarUrlMediaCliente(marca.logo_imagen_url);
  if (marca.logo_tipo === "imagen" && logoUrl) {
    const img = document.createElement("img");
    img.className = "brand-logo-img";
    img.alt = marca.titulo || "Logo";
    img.src = logoUrl;
    img.addEventListener("error", () => {
      el.replaceChildren();
      el.textContent = marca.logo_icono || "₿";
    });
    el.appendChild(img);
  } else {
    el.textContent = marca.logo_icono || "₿";
  }
}

export function aplicarPreferenciasVisuales(prefs) {
  if (!prefs) return;
  const root = document.documentElement;
  const modo = prefs.modo === "light" ? "light" : "dark";
  root.setAttribute("data-theme", modo);

  const basePaleta = modo === "light" ? PRESETS_UI.moderno.colores_claro : PRESETS_UI.moderno.colores_oscuro;
  const rawPaleta = (modo === "light" ? prefs.colores_claro : prefs.colores_oscuro) || {};
  const paleta = {};
  for (const [k, defVal] of Object.entries(basePaleta)) {
    paleta[k] = esHexValido(rawPaleta[k]) ? rawPaleta[k] : defVal;
  }
  const estilo = prefs.estilo || {};
  const marca = prefs.marca || {};
  const utilidades = prefs.utilidades || {};

  // Colores base y derivados seguros
  root.style.setProperty("--bg-app", paleta.bg_app);
  root.style.setProperty("--bg-sidebar", paleta.bg_sidebar);
  root.style.setProperty("--bg-surface", paleta.bg_surface);
  root.style.setProperty("--bg-elevated", paleta.bg_elevated);
  root.style.setProperty("--border", paleta.border);
  root.style.setProperty(
    "--border-strong",
    mezclarHex(paleta.border, paleta.text_primary, modo === "light" ? 0.28 : 0.22)
  );
  root.style.setProperty("--bg-hover", mezclarHex(paleta.bg_elevated, paleta.text_primary, 0.08));
  root.style.setProperty("--text-primary", paleta.text_primary);
  root.style.setProperty("--text-secondary", paleta.text_secondary);
  root.style.setProperty("--text-muted", mezclarHex(paleta.text_secondary, paleta.bg_surface, 0.35));

  root.style.setProperty("--accent", paleta.accent);
  root.style.setProperty(
    "--accent-hover",
    mezclarHex(paleta.accent, modo === "light" ? "#000000" : "#ffffff", 0.14)
  );
  root.style.setProperty("--accent-soft", rgba(paleta.accent, 0.15));
  root.style.setProperty("--accent-contrast", contrasteHex(paleta.accent));

  root.style.setProperty("--btn-secondary-bg", paleta.btn_secondary_bg);
  root.style.setProperty("--btn-secondary-text", paleta.btn_secondary_text);

  root.style.setProperty("--ingreso", paleta.ingreso);
  root.style.setProperty("--ingreso-soft", rgba(paleta.ingreso, 0.14));
  root.style.setProperty("--ingreso-contrast", contrasteHex(paleta.ingreso));
  root.style.setProperty("--egreso", paleta.egreso);
  root.style.setProperty("--egreso-soft", rgba(paleta.egreso, 0.14));
  root.style.setProperty("--egreso-contrast", contrasteHex(paleta.egreso));
  root.style.setProperty("--alerta", paleta.alerta);
  root.style.setProperty("--alerta-soft", rgba(paleta.alerta, 0.15));

  // Opacidad y cristal
  const cardAlpha = Math.min(1, Math.max(0.55, Number(estilo.tarjetas_opacidad ?? 100) / 100));
  root.style.setProperty("--bg-surface-card", rgba(paleta.bg_surface, cardAlpha));
  root.style.setProperty("--bg-sidebar-card", rgba(paleta.bg_sidebar, Math.min(1, cardAlpha + 0.05)));
  root.style.setProperty("--card-blur", `${Number(estilo.tarjetas_blur ?? 0)}px`);

  // Bordes y tipografía
  const radio = Number(estilo.radio_bordes ?? 12);
  root.style.setProperty("--radius", `${radio}px`);
  root.style.setProperty("--radius-sm", `${Math.max(0, Math.round(radio * 0.67))}px`);
  root.style.setProperty("--font-base", FUENTES_UI[estilo.fuente] || FUENTES_UI.moderna);
  root.style.setProperty("--font-size-base", `${Number(estilo.tamano_fuente ?? 14)}px`);

  // Sombras
  const tipoSombra = estilo.sombras || "suave";
  if (tipoSombra === "ninguna") {
    root.style.setProperty("--shadow-sm", "none");
    root.style.setProperty("--shadow-lg", "0 6px 20px rgba(0, 0, 0, 0.18)");
  } else if (tipoSombra === "profunda") {
    root.style.setProperty("--shadow-sm", "0 10px 28px rgba(0, 0, 0, 0.36)");
    root.style.setProperty("--shadow-lg", "0 24px 60px rgba(0, 0, 0, 0.62)");
  } else if (tipoSombra === "glow") {
    root.style.setProperty(
      "--shadow-sm",
      `0 0 0 1px ${rgba(paleta.accent, 0.2)}, 0 6px 22px ${rgba(paleta.accent, 0.18)}`
    );
    root.style.setProperty(
      "--shadow-lg",
      `0 0 32px ${rgba(paleta.accent, 0.32)}, 0 16px 40px rgba(0, 0, 0, 0.55)`
    );
  } else {
    root.style.setProperty(
      "--shadow-sm",
      modo === "light"
        ? "0 1px 3px rgba(15, 23, 42, 0.08), 0 4px 12px rgba(15, 23, 42, 0.05)"
        : "0 2px 8px rgba(0, 0, 0, 0.25)"
    );
    root.style.setProperty(
      "--shadow-lg",
      modo === "light" ? "0 18px 44px rgba(15, 23, 42, 0.16)" : "0 18px 48px rgba(0, 0, 0, 0.55)"
    );
  }

  // Imagen de fondo y velo de contraste
  const bgLayer = document.getElementById("app-bg-layer");
  if (bgLayer) {
    const fondoUrl = validarUrlMediaCliente(estilo.fondo_imagen_url);
    if (fondoUrl) {
      bgLayer.style.backgroundImage = `url("${fondoUrl}")`;
      bgLayer.style.setProperty(
        "--bg-veil",
        rgba(paleta.bg_app, Number(estilo.fondo_velo_opacidad ?? 65) / 100)
      );
      document.body.classList.add("has-bg-image");
    } else {
      bgLayer.style.backgroundImage = "none";
      document.body.classList.remove("has-bg-image");
    }
  }

  // Marca: título, subtítulo y logo
  const titulo = marca.titulo || "EconomyTracker";
  const subtitulo = marca.subtitulo || "";
  document.title = subtitulo ? `${titulo} — ${subtitulo}` : titulo;

  const brandStrong = document.querySelector(".brand-text strong");
  const brandSub = document.querySelector(".brand-text span");
  if (brandStrong) brandStrong.textContent = titulo;
  if (brandSub) {
    brandSub.textContent = subtitulo;
    brandSub.classList.toggle("hidden", !subtitulo);
  }
  renderLogoContenedor(document.querySelector(".brand-logo"), marca);
  renderLogoContenedor(document.querySelector(".mobile-brand"), marca);

  // Sincronizar utilidades globales
  if (utilidades.moneda) setMoneda(utilidades.moneda);
  setPrivacidad(Boolean(utilidades.modo_privacidad));
}

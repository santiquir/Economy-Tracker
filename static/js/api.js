// static/js/api.js

function buildQuery(params = {}) {
  const sp = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== "") {
      sp.append(key, String(val));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

async function request(path, { method = "GET", body = undefined, params = undefined } = {}) {
  const url = `${path}${buildQuery(params)}`;
  const options = {
    method,
    headers: {},
  };

  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let resp;
  try {
    resp = await fetch(url, options);
  } catch {
    const err = new Error("No se pudo conectar con el servidor de EconomyTracker.");
    err.status = 0;
    throw err;
  }

  if (resp.status === 204) {
    return null;
  }

  const rawText = await resp.text();
  let data = null;
  if (rawText) {
    try {
      data = JSON.parse(rawText);
    } catch {
      data = null;
    }
  }

  if (!resp.ok) {
    let mensaje = `Error HTTP ${resp.status}`;
    if (data && data.detail !== undefined) {
      if (Array.isArray(data.detail)) {
        mensaje = data.detail
          .map((item) => {
            if (typeof item === "string") return item;
            const loc = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
            return loc ? `${loc}: ${item.msg}` : (item.msg || JSON.stringify(item));
          })
          .join(" | ");
      } else if (typeof data.detail === "string") {
        mensaje = data.detail;
      }
    }
    const err = new Error(mensaje);
    err.status = resp.status;
    err.data = data;
    throw err;
  }

  return data;
}

export const api = {
  health: () => request("/health"),

  // Cuentas
  listarCuentas: () => request("/cuentas/"),
  crearCuenta: (payload) => request("/cuentas/", { method: "POST", body: payload }),
  actualizarCuenta: (id, payload) => request(`/cuentas/${id}`, { method: "PATCH", body: payload }),
  eliminarCuenta: (id) => request(`/cuentas/${id}`, { method: "DELETE" }),

  // Categorías
  listarCategorias: () => request("/categorias/"),
  crearCategoria: (payload) => request("/categorias/", { method: "POST", body: payload }),
  actualizarCategoria: (id, payload) => request(`/categorias/${id}`, { method: "PATCH", body: payload }),
  eliminarCategoria: (id) => request(`/categorias/${id}`, { method: "DELETE" }),

  // Transacciones
  listarTransacciones: (params) => request("/transacciones/", { params }),
  crearTransaccion: (payload) => request("/transacciones/", { method: "POST", body: payload }),
  actualizarTransaccion: (id, payload) => request(`/transacciones/${id}`, { method: "PATCH", body: payload }),
  eliminarTransaccion: (id) => request(`/transacciones/${id}`, { method: "DELETE" }),

  // Transferencias
  listarTransferencias: (params) => request("/transferencias/", { params }),
  crearTransferencia: (payload) => request("/transferencias/", { method: "POST", body: payload }),
  actualizarTransferencia: (id, payload) => request(`/transferencias/${id}`, { method: "PATCH", body: payload }),
  eliminarTransferencia: (id) => request(`/transferencias/${id}`, { method: "DELETE" }),

  // Presupuestos
  listarPresupuestos: (params) => request("/presupuestos/", { params }),
  resumenPresupuestos: (mesAnio) => request("/presupuestos/resumen", { params: { mes_anio: mesAnio } }),
  crearPresupuesto: (payload) => request("/presupuestos/", { method: "POST", body: payload }),
  actualizarPresupuesto: (id, payload) => request(`/presupuestos/${id}`, { method: "PATCH", body: payload }),
  eliminarPresupuesto: (id) => request(`/presupuestos/${id}`, { method: "DELETE" }),

  // Reportes
  patrimonio: () => request("/reportes/patrimonio"),
  flujo: (params) => request("/reportes/flujo", { params }),
  categoriasReporte: (params) => request("/reportes/categorias", { params }),
  evolucion: (params) => request("/reportes/evolucion", { params }),
  dashboard: (params) => request("/reportes/dashboard", { params }),

  // Inteligencia Artificial
  estadoIA: () => request("/ia/estado"),
  configuracionIA: () => request("/ia/configuracion"),
  actualizarConfiguracionIA: (payload) => request("/ia/configuracion", { method: "PATCH", body: payload }),
  analizarIA: (payload = {}) => request("/ia/analizar", { method: "POST", body: payload }),

  // Preferencias y Personalización UI
  obtenerPreferencias: () => request("/preferencias/"),
  actualizarPreferencias: (payload) => request("/preferencias/", { method: "PATCH", body: payload }),
  reemplazarPreferencias: (payload) => request("/preferencias/", { method: "PUT", body: payload }),
  resetearPreferencias: () => request("/preferencias/reset", { method: "POST" }),
  subirImagenUI: (destino, contenidoBase64) =>
    request("/preferencias/imagen", {
      method: "POST",
      body: { destino, contenido_base64: contenidoBase64 },
    }),
};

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
      } else if (data.detail && typeof data.detail.mensaje === "string") {
        mensaje = data.detail.mensaje;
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
  listarCuentas: (params) => request("/cuentas/", { params }),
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
  eliminarTransaccion: (id, params) => request(`/transacciones/${id}`, { method: "DELETE", params }),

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
  patrimonio: (params) => request("/reportes/patrimonio", { params }),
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

  // Respaldo y Restauración de Cuenta
  exportarRespaldo: (params) => request("/respaldo/exportar", { params }),
  validarRespaldo: (payload) => request("/respaldo/validar", { method: "POST", body: payload }),
  importarRespaldo: (payload) => request("/respaldo/importar", { method: "POST", body: payload }),

  // Divisas y Cotizaciones (DolarApi con respaldo offline)
  cotizacionesDivisas: (params) => request("/divisas/cotizaciones", { params }),
  dolarPorCasa: (casa, params) =>
    request(`/divisas/dolares/${encodeURIComponent(casa)}`, { params }),

  // Ahorros, Metas e Hitos
  resumenAhorros: (params) => request("/ahorros/resumen", { params }),
  listarAhorros: () => request("/ahorros/"),
  obtenerAhorro: (id) => request(`/ahorros/${id}`),
  crearAhorro: (payload) => request("/ahorros/", { method: "POST", body: payload }),
  actualizarAhorro: (id, payload) => request(`/ahorros/${id}`, { method: "PATCH", body: payload }),
  eliminarAhorro: (id) => request(`/ahorros/${id}`, { method: "DELETE" }),
  listarMovimientosAhorro: (id, params) => request(`/ahorros/${id}/movimientos`, { params }),
  crearMovimientoAhorro: (id, payload) =>
    request(`/ahorros/${id}/movimientos`, { method: "POST", body: payload }),
  crearHitoAhorro: (id, payload) => request(`/ahorros/${id}/hitos`, { method: "POST", body: payload }),
  actualizarHitoAhorro: (id, hitoId, payload) =>
    request(`/ahorros/${id}/hitos/${hitoId}`, { method: "PATCH", body: payload }),
  eliminarHitoAhorro: (id, hitoId) =>
    request(`/ahorros/${id}/hitos/${hitoId}`, { method: "DELETE" }),

  // Actualizaciones desde GitHub
  estadoActualizacion: (params) => request("/actualizaciones/estado", { params }),
  configuracionActualizacion: () => request("/actualizaciones/configuracion"),
  actualizarConfiguracionActualizacion: (payload) =>
    request("/actualizaciones/configuracion", { method: "PATCH", body: payload }),
  aplicarActualizacion: (payload = {}) =>
    request("/actualizaciones/aplicar", { method: "POST", body: payload }),

  // Control interno de sesión en modo escritorio
  estadoEscritorio: () => request("/sistema/escritorio/estado"),
};

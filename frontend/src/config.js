// Build-time settings (Vite inlines import.meta.env.VITE_* into the bundle).
const env = import.meta.env;

export const config = {
  apiUrl: (env.VITE_API_URL || "").replace(/\/+$/, ""),
  tenantId: env.VITE_ENTRA_TENANT_ID || "",
  clientId: env.VITE_ENTRA_CLIENT_ID || "",
  gaMeasurementId: env.VITE_GA_MEASUREMENT_ID || "",
};

export const missingConfig = ["apiUrl", "tenantId", "clientId"].filter((k) => !config[k]);

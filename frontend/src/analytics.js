// Google Analytics 4 via gtag.js. Without a measurement ID (e.g. local dev) every call is a no-op.

export function initAnalytics(measurementId) {
  if (!measurementId || window.gtag) return;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function gtag() {
    window.dataLayer.push(arguments); // gtag.js expects the arguments object, not an array
  };
  window.gtag("js", new Date());
  window.gtag("config", measurementId);

  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`;
  document.head.appendChild(script);
}

export function trackEvent(name, params = {}) {
  if (window.gtag) window.gtag("event", name, params);
}

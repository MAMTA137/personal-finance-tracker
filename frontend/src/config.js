// Backend address. In development the Flask server runs separately (see
// frontend/.env); when deployed on Vercel the API is served from the same site
// under /api, so the default for production builds is the site itself ('').
// Vite only exposes variables that start with VITE_ to the browser.
const configured = import.meta.env.VITE_API_URL
export const API_BASE_URL = (configured ?? (import.meta.env.PROD ? '' : 'http://127.0.0.1:5000')).replace(/\/$/, '')

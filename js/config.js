/* BulkPool runtime configuration. Edit this file to connect services; no build step needed. */
window.BP_CONFIG = {
  /* Backend REST base URL, e.g. 'https://api.example.com/v1'.
     Leave empty for demo mode: sample data stays in this browser and anything that
     needs a server (sign in, one-time codes, verification, account deletion) reports
     that it is not connected instead of pretending to succeed. */
  apiBase: location.origin + '/api',

  /* Address search.
     - provider 'geoapify' with an apiKey enables suggestions while typing.
     - With no key the app falls back to the public OpenStreetMap Nominatim service,
       which forbids type-ahead, so suggestions appear when the user presses Search or Enter. */
  geocoder: { provider: 'geoapify', apiKey: '90715a3df4094a258467bb13b8799406' },

  /* Vector basemap style (OpenFreeMap needs no key). */
  mapStyle: 'https://tiles.openfreemap.org/styles/liberty',

  defaultLocation: { label: 'Karachi, Pakistan', short: 'Karachi', lat: 24.8607, lng: 67.0011 },
  supportEmail: 'support@example.com',
  maxUploadMB: 20,
  allowedUploadExt: ['jpg', 'jpeg', 'png', 'webp', 'gif', 'mp4', 'webm', 'pdf', 'doc', 'docx', 'txt'],
  otpResendSeconds: 30
};

/* Local development: serving the frontend on port 5500 connects it to the local backend.
   For a deployed site, set apiBase above to your backend's HTTPS URL. */
if (['localhost', '127.0.0.1'].includes(location.hostname) && location.port === '5500') {
  window.BP_CONFIG.apiBase = 'http://127.0.0.1:8000';
}

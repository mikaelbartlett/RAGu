#!/bin/sh
set -e

# Determine API URL exposed to the browser. Prefer PUBLIC_API_URL, fall back to API_URL,
# and default to localhost mapping if neither provided.
API_URL_VALUE="${PUBLIC_API_URL:-${API_URL:-}}"
if [ -z "$API_URL_VALUE" ]; then
  API_URL_VALUE="http://localhost:8000/chat"
fi

mkdir -p /app/js
cat > /app/js/config.js <<EOF
(function () {
  const apiUrl = "${API_URL_VALUE}";
  window.API_URL = apiUrl;
  window.appConfig = window.appConfig || {};
  window.appConfig.apiUrl = apiUrl;
})();
EOF

exec live-server --host=0.0.0.0 --port=4173 --watch=. --no-browser

(function () {
  const apiUrl = "http://localhost:8000/chat";
  window.API_URL = apiUrl;
  window.appConfig = window.appConfig || {};
  window.appConfig.apiUrl = apiUrl;
})();

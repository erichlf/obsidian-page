(function () {
  var button = document.querySelector(".theme-toggle");
  if (!button) {
    return;
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark"
      ? "dark"
      : "light";
  }

  function updateButton() {
    button.setAttribute(
      "aria-pressed",
      currentTheme() === "dark" ? "true" : "false"
    );
  }

  function syncGiscus(theme) {
    var script = document.querySelector(
      'script[src="https://giscus.app/client.js"]'
    );
    var configured = script && script.getAttribute("data-theme");
    if (
      configured !== "preferred_color_scheme" &&
      configured !== "light" &&
      configured !== "dark"
    ) {
      return;
    }
    var frame = document.querySelector("iframe.giscus-frame");
    if (frame && frame.contentWindow) {
      frame.contentWindow.postMessage(
        { giscus: { setConfig: { theme: theme } } },
        "https://giscus.app"
      );
    }
  }

  button.removeAttribute("hidden");
  updateButton();

  button.addEventListener("click", function () {
    var next = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("mdo-theme", next);
    } catch (e) {}
    updateButton();
    syncGiscus(next);
  });

  window.addEventListener("load", function () {
    var stored = null;
    try {
      stored = localStorage.getItem("mdo-theme");
    } catch (e) {}
    if (stored === "dark" || stored === "light") {
      syncGiscus(currentTheme());
    }
  });

  window.addEventListener("storage", function (event) {
    if (
      event.key !== "mdo-theme" ||
      (event.newValue !== "dark" && event.newValue !== "light")
    ) {
      return;
    }
    document.documentElement.setAttribute("data-theme", event.newValue);
    updateButton();
  });
})();

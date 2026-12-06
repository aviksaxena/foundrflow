/* Loaded in <head> before first paint to avoid a flash of the wrong theme. */
(function () {
  var KEY = "ff-theme", root = document.documentElement, mq = window.matchMedia("(prefers-color-scheme: dark)");
  function stored() { try { var v = localStorage.getItem(KEY); return v === "dark" || v === "light" ? v : null; } catch (e) { return null; } }
  function apply(t) {
    root.dataset.theme = t;
    var m = document.querySelector('meta[name="theme-color"]');
    if (m) m.setAttribute("content", t === "dark" ? "#0D1024" : "#1A1F4B");
    document.dispatchEvent(new CustomEvent("themechange", { detail: t }));
  }
  root.dataset.theme = stored() || (mq.matches ? "dark" : "light");
  window.FFTheme = {
    get: function () { return root.dataset.theme; },
    isExplicit: function () { return stored() !== null; },
    set: function (t) {
      root.classList.add("theme-anim");
      apply(t);
      try { localStorage.setItem(KEY, t); } catch (e) { /* storage blocked: preference lasts for this visit only */ }
      setTimeout(function () { root.classList.remove("theme-anim"); }, 350);
    },
    toggle: function () { this.set(this.get() === "dark" ? "light" : "dark"); },
    useSystem: function () {
      try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
      root.classList.add("theme-anim"); apply(mq.matches ? "dark" : "light");
      setTimeout(function () { root.classList.remove("theme-anim"); }, 350);
    }
  };
  var onChange = function (e) { if (!stored()) { root.classList.add("theme-anim"); apply(e.matches ? "dark" : "light"); setTimeout(function () { root.classList.remove("theme-anim"); }, 350); } };
  if (mq.addEventListener) mq.addEventListener("change", onChange); else if (mq.addListener) mq.addListener(onChange);
})();

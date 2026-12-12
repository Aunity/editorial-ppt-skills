(() => {
  const slides = [...document.querySelectorAll("[data-slide]")];
  const exporting = new URLSearchParams(location.search).has("export");
  document.body.classList.toggle("export", exporting);
  function show(n) {
    n = Math.max(1, Math.min(slides.length, n));
    slides.forEach((s, i) => { s.hidden = i !== n - 1; });
    document.querySelector("#page-count").textContent = n + " / " + slides.length;
    history.replaceState(null, "", "#slide-" + n);
    document.querySelector("#prev").disabled = n === 1;
    document.querySelector("#next").disabled = n === slides.length;
  }
  function current() { return Number(location.hash.replace("#slide-", "")) || 1; }
  function fit() {
    const scale = Math.min((innerWidth - (exporting ? 0 : 32)) / 1600,
                          (innerHeight - (exporting ? 0 : 84)) / 900, 1);
    document.documentElement.style.setProperty("--scale", Math.max(.1, scale));
  }
  document.querySelector("#prev").onclick = () => show(current() - 1);
  document.querySelector("#next").onclick = () => show(current() + 1);
  document.addEventListener("keydown", e => {
    if (e.key === "ArrowRight") show(current() + 1);
    if (e.key === "ArrowLeft") show(current() - 1);
  });
  addEventListener("resize", fit);
  addEventListener("hashchange", () => show(current()));
  fit(); show(current());
})();

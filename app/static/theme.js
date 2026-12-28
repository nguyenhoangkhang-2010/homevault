"use strict";
/* Chạy trước khi vẽ trang để không bị chớp sai màu. */
const prefs = {
  get(k, d) { try { return localStorage.getItem(`kho-${k}`) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(`kho-${k}`, v); } catch {} },
};
const systemDark = matchMedia("(prefers-color-scheme: dark)");
const systemCalm = matchMedia("(prefers-reduced-motion: reduce)");
const isDark = () => { const t = prefs.get("theme", "auto"); return t === "auto" ? systemDark.matches : t === "dark"; };
const isCalm = () => systemCalm.matches || prefs.get("motion", "on") === "off";
function applyLook() {
  const root = document.documentElement;
  root.dataset.theme = isDark() ? "dark" : "light";
  root.dataset.motion = isCalm() ? "off" : "on";
  document.querySelector('meta[name="theme-color"]').content = isDark() ? "#000000" : "#f2f2f7";
}
applyLook();
systemDark.addEventListener("change", applyLook);
systemCalm.addEventListener("change", applyLook);

"use strict";
const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";

function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids);
  return node;
}
function icon(name) {
  const svg = document.createElementNS(SVG, "svg");
  const use = document.createElementNS(SVG, "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}
const SPRING = CSS.supports("transition-timing-function", "linear(0, 1)") ? "linear(0, 0.064, 0.209, 0.383, 0.554, 0.703, 0.822, 0.911, 0.971, 1.009, 1.029, 1.038, 1.038, 1.034, 1.027, 1.02, 1.014, 1.009, 1.005, 1.002, 1, 0.999, 0.999, 0.999, 0.999, 0.999, 0.999, 0.999, 1)" : "cubic-bezier(.2, .9, .3, 1)";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const num = (n, digits = 0) => n.toLocaleString("vi-VN", { maximumFractionDigits: digits });
function bytes(n) {
  if (n < 1024) return `${n}\u00a0B`;
  const units = ["KB", "MB", "GB", "TB"];
  let i = -1;
  do { n /= 1024; i++; } while (n >= 1000 && i < 3);
  return `${num(n, n < 10 ? 1 : 0)}\u00a0${units[i]}`;
}
const dateTime = (s) => new Date(s).toLocaleString("vi-VN", { dateStyle: "medium", timeStyle: "short" });

let toastTimer;
function toast(text, action, run) {
  const box = $("toast");
  box.replaceChildren(el("span", { textContent: text }));
  if (action) box.append(el("button", { textContent: action, onclick: () => { box.hidden = true; run(); } }));
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), action ? 7000 : 4000);
}

class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}
async function api(path, body, method = "POST") {
  let r;
  try {
    r = await fetch(`/api/${path}`, body === undefined ? {} : {
      method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch { throw new ApiError(0, "Mất kết nối với máy tính. Kiểm tra Wi-Fi và Kho Nhà còn chạy không"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && path !== "login") showLogin();
    // Giao diện mới nhưng máy chủ vẫn là bản cũ đang chạy.
    if (["Not Found", "Method Not Allowed"].includes(data.detail)) throw new ApiError(r.status, "Kho Nhà vừa có bản mới. Đóng cửa sổ đen và chạy lại start.bat");
    throw new ApiError(r.status, typeof data.detail === "string" ? data.detail : "Máy tính báo lỗi. Thử lại");
  }
  return data;
}
const guard = (fn) => async (...args) => { try { await fn(...args); } catch (e) { if (e.status !== 401) toast(e.message); } };

/* ---- Menu kính ---- */
let menu = null;
function closeMenu(focus) {
  if (!menu) return;
  const { node, anchor } = menu;
  menu = null;
  anchor.setAttribute("aria-expanded", "false");
  anchor.classList.remove("held");
  if (focus) anchor.focus();
  if (isCalm()) return node.remove();
  node.animate([{ scale: 1, opacity: 1 }, { scale: .8, opacity: 0 }], { duration: 160, easing: "ease-in", fill: "forwards" }).finished.then(() => node.remove(), () => node.remove());
}
function openMenu(anchor, items) {
  if (menu) return closeMenu();
  const node = el("div", { className: "menu glass" });
  node.setAttribute("role", "menu");
  for (const it of items) {
    if (!it) { node.append(el("hr")); continue; }
    const b = el("button", { className: it.red ? "red" : "", onclick: () => { closeMenu(); it.run(); } }, icon(it.icon), el("span", { textContent: it.label }));
    b.setAttribute("role", "checked" in it ? "menuitemradio" : "menuitem");
    if ("checked" in it) b.setAttribute("aria-checked", it.checked);
    if (it.checked) { const t = icon("check"); t.setAttribute("class", "tick"); b.append(t); }
    node.append(b);
  }
  document.body.append(node);
  const r = anchor.getBoundingClientRect(), w = node.offsetWidth, h = node.offsetHeight;
  const left = Math.max(12, Math.min(r.left + r.width / 2 > innerWidth / 2 ? r.right - w : r.left, innerWidth - w - 12));
  const below = r.bottom + 8 + h < innerHeight - 12;
  const top = below ? r.bottom + 8 : Math.max(12, r.top - h - 8);
  Object.assign(node.style, { left: `${left}px`, top: `${top}px`, transformOrigin: `${r.left + r.width / 2 - left}px ${below ? 0 : h}px` });
  menu = { node, anchor };
  anchor.setAttribute("aria-expanded", "true");
  if (!isCalm()) node.animate([{ scale: .3, opacity: 0 }, { opacity: 1, offset: .35 }, { scale: 1, opacity: 1 }], { duration: 480, easing: SPRING });
  (node.querySelector("[aria-checked=true]") || node.querySelector("button")).focus({ preventScroll: true });
  node.onkeydown = (e) => {
    const all = [...node.querySelectorAll("button")], i = all.indexOf(document.activeElement);
    const to = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: -1 }[e.key];
    if (to !== undefined) { e.preventDefault(); all.at(to % all.length).focus(); }
    if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); closeMenu(true); }
  };
}
addEventListener("pointerdown", (e) => {
  if (menu && !menu.node.contains(e.target) && !menu.anchor.contains(e.target)) closeMenu();
}, true);
addEventListener("scroll", () => closeMenu(), { passive: true });
addEventListener("resize", () => closeMenu());

/* Hộp xác nhận, trả về true khi người dùng đồng ý. */
function ask(title, text, yes, no = "Hủy") {
  const d = $("confirm");
  $("c-title").textContent = title;
  $("c-text").textContent = text;
  $("c-yes").textContent = yes;
  $("c-yes").className = "danger";
  $("c-yes").hidden = !yes;
  d.querySelector("[value=no]").textContent = no;
  d.returnValue = "no";
  d.showModal();
  d.querySelector("[value=no]").focus();
  return new Promise((done) => { d.onclose = () => done(d.returnValue === "yes"); });
}

/* ---- Sáng, tối và chuyển động ---- */
function refreshLook() {
  applyLook();
  document.querySelectorAll(".theme-toggle").forEach((b) => b.replaceChildren(icon(isDark() ? "sun" : "moon")));
  document.querySelectorAll("#looks button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.look === prefs.get("theme", "auto")));
  $("motion").setAttribute("aria-checked", prefs.get("motion", "on") === "on");
}
function setTheme(mode, e) {
  prefs.set("theme", mode);
  if (isCalm() || !document.startViewTransition || document.documentElement.dataset.theme === (isDark() ? "dark" : "light")) return refreshLook();
  const r = e.currentTarget.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const size = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(refreshLook).ready.then(() => document.documentElement.animate(
    { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${size}px at ${x}px ${y}px)`] },
    { duration: 550, easing: "cubic-bezier(.32, .72, 0, 1)", pseudoElement: "::view-transition-new(root)" })).catch(() => {});
}
document.querySelectorAll(".theme-toggle").forEach((b) => (b.onclick = (e) => setTheme(isDark() ? "light" : "dark", e)));
document.querySelectorAll("#looks button").forEach((b) => (b.onclick = (e) => setTheme(b.dataset.look, e)));
$("motion").onclick = () => { prefs.set("motion", prefs.get("motion", "on") === "on" ? "off" : "on"); refreshLook(); };
systemDark.addEventListener("change", refreshLook);
refreshLook();

/* ---- Đăng nhập và chuyển trang ---- */
function showLogin() {
  closeMenu();
  if ($("viewer").open) closeViewer();
  for (const id of ["confirm", "password-sheet", "storage-sheet", "guide"]) if ($(id).open) $(id).close();
  $("shell").hidden = true;
  $("login").hidden = false;
}
$("login-form").onsubmit = async (e) => {
  e.preventDefault();
  $("login-error").textContent = "";
  try {
    await api("login", { password: $("password").value });
    $("password").value = "";
    enter();
  } catch (err) {
    $("login-error").textContent = err.message;
    $("login").classList.remove("wrong");
    void $("login").offsetWidth;
    $("login").classList.add("wrong");
    $("password").select();
  }
};
document.querySelectorAll(".logout").forEach((b) => (b.onclick = guard(async () => {
  const text = uploading ? "Đang có file tải lên. Đăng xuất sẽ dừng các file chưa xong." : "Ảnh vẫn nằm an toàn trên máy tính. Bạn cần mật khẩu để vào lại.";
  if (!await ask("Đăng xuất khỏi Kho Nhà?", text, "Đăng xuất")) return;
  stopUpload();
  await api("logout", {});
  showLogin();
  if (!isCalm()) $("login").animate([{ opacity: 0, transform: "scale(1.04)" }, { opacity: 1, transform: "none" }], { duration: 420, easing: "ease-out" });
})));

function enter() {
  $("login").hidden = true;
  $("shell").hidden = false;
  $("login").classList.remove("wrong");
  show("library");
  loadSide();
  if (!isCalm()) $("shell").querySelector("main").animate([{ opacity: 0, transform: "scale(.97)" }, { opacity: 1, transform: "none" }], { duration: 520, easing: SPRING });
  if (!prefs.get("guide")) openGuide();
}
const VIEWS = ["library", "upload", "storage", "settings"];
let shown = "";
/* Giọt kính trượt tới mục mới và hơi kéo giãn khi di chuyển. */
function slide(group, i) {
  if (group.dataset.i === String(i)) return;
  group.dataset.i = i;
  const lens = group.querySelector(".lens");
  lens.classList.remove("move");
  void lens.offsetWidth;
  lens.classList.add("move");
}
addEventListener("scroll", () => document.body.classList.toggle("scrolled", scrollY > 24), { passive: true });
function show(view, trash = false) {
  for (const name of VIEWS) $(`view-${name}`).hidden = name !== view;
  const tab = trash ? "storage" : view;
  document.querySelectorAll("nav button").forEach((b) =>
    b.dataset.view === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  const from = Number($("tabs").dataset.i), to = VIEWS.indexOf(tab);
  slide($("tabs"), to);
  closeMenu();
  $("back").hidden = !trash;
  if (shown && shown !== view + trash && !isCalm()) $(`view-${view}`).animate([{ opacity: 0, transform: `translateX(${Math.sign(to - from) * 28}px)` }, { opacity: 1, transform: "none" }], { duration: 420, easing: "cubic-bezier(.32, .72, 0, 1)" });
  shown = view + trash;
  setSelecting(false);
  if (view === "library") { lib.trash = trash; $("library-title").textContent = trash ? "Thùng rác" : "Thư viện"; reload(); }
  if (view === "library" && !trash) loadCollections();
  $("collections").hidden = trash;
  if (view === "storage") loadStorage();
  if (view === "settings") loadSettings();
  scrollTo(0, 0);
}
$("back").onclick = () => show("storage");
document.querySelectorAll("[data-view]").forEach((b) => (b.onclick = () => show(b.dataset.view)));

/* ---- Thư viện ---- */
const lib = { items: [], kind: "all", sort: "date", q: "", trash: false, more: false, selecting: false, picked: new Set(), run: 0 };

const reload = guard(async () => { await load(true); });
async function load(reset) {
  const run = ++lib.run;
  const query = new URLSearchParams({ kind: lib.kind, sort: lib.sort, q: lib.q, trash: lib.trash, offset: reset ? 0 : lib.items.length });
  const page = await api(`files?${query}`);
  if (run !== lib.run) return;
  lib.items = reset ? page.items : lib.items.concat(page.items);
  lib.more = page.more;
  if (reset) $("grid").replaceChildren();
  page.items.forEach(addTile);
  $("more").hidden = !page.more;
  $("select").hidden = !lib.items.length;
  $("trash-bar").hidden = !lib.trash || !lib.items.length;
  renderEmpty();
}
function addTile(item) {
  const key = ["date", "oldest"].includes(lib.sort) ? monthName(item.taken_at) : SORTS[lib.sort][0];
  let group = $("grid").lastElementChild;
  if (!group || group.dataset.key !== key) {
    group = el("section", {}, el("h2", { className: "month", textContent: key }), el("div", { className: "tiles" }));
    group.dataset.key = key;
    $("grid").append(group);
  }
  const b = el("button", { className: "tile" });
  b.setAttribute("aria-label", `${item.name}, ${bytes(item.size)}`);
  b.dataset.id = item.id;
  const plain = () => el("div", { className: "plain" }, icon(item.kind === "photo" ? "photo" : item.kind === "video" ? "play" : "file"),
    el("span", { textContent: item.name }));
  if (item.has_thumb) {
    const img = el("img", { src: `/api/files/${item.id}/thumb`, alt: "", loading: "lazy" });
    img.onerror = () => img.replaceWith(plain());
    b.append(img);
  } else b.append(plain());
  if (item.kind === "video" || ["size", "small"].includes(lib.sort)) {
    const tag = el("span", { className: "tag" });
    if (item.kind === "video") tag.append(icon("play"));
    tag.append(bytes(item.size));
    b.append(tag);
  }
  if (item.favorite) b.append(love());
  b.onclick = () => {
    if (b.dataset.held) return delete b.dataset.held;
    lib.selecting ? toggle(b, item.id) : openViewer(item.id, true);
  };
  b.oncontextmenu = (e) => { e.preventDefault(); if (!b.dataset.held) tileMenu(b, item); };
  // Safari trên iPhone không có sự kiện contextmenu nên tự đo thời gian nhấn giữ.
  let hold;
  b.ontouchstart = () => { hold = setTimeout(() => { b.dataset.held = "1"; tileMenu(b, item); }, 480); };
  b.ontouchmove = b.ontouchcancel = () => clearTimeout(hold);
  b.ontouchend = (e) => { clearTimeout(hold); if (b.dataset.held) { e.preventDefault(); delete b.dataset.held; } };
  if (lib.selecting) markable(b);
  group.lastElementChild.append(b);
}
function love() {
  const s = icon("heart");
  s.setAttribute("class", "love");
  return s;
}
function tileMenu(b, item) {
  if (lib.selecting) return;
  closeMenu();
  b.classList.add("held");
  const pick = { label: "Chọn nhiều", icon: "check", run: () => { setSelecting(true); toggle(b, item.id); } };
  openMenu(b, lib.trash ? [
    { label: "Khôi phục", icon: "back", run: guard(() => change("restore", [item.id])) }, pick,
  ] : [
    { label: "Xem", icon: "eye", run: () => openViewer(item.id, true) },
    { label: item.favorite ? "Bỏ yêu thích" : "Yêu thích", icon: "heart", run: guard(() => setFavorite(item)) },
    { label: "Tải về", icon: "down", run: () => el("a", { href: `/api/files/${item.id}/raw?download=1` }).click() },
    pick, null,
    { label: "Bỏ vào thùng rác", icon: "trash", red: true, run: guard(() => change("trash", [item.id])) },
  ]);
}
async function setFavorite(item) {
  await api(`files/${item.favorite ? "unfavorite" : "favorite"}`, { ids: [item.id] });
  item.favorite = item.favorite ? 0 : 1;
  const b = document.querySelector(`.tile[data-id="${item.id}"]`);
  b?.querySelector(".love")?.remove();
  if (item.favorite) b?.append(love());
  if (!$("viewer").open) toast(item.favorite ? "Đã thêm vào Yêu thích" : "Đã bỏ khỏi Yêu thích");
  loadCollections();
}
const SORTS = {
  date: ["Mới nhất", "clock"], oldest: ["Cũ nhất", "back"], added: ["Mới cất", "box"],
  size: ["Nặng nhất", "big"], small: ["Nhẹ nhất", "small"], name: ["Tên A đến Z", "text"],
};
function setSort(key) {
  lib.sort = key;
  $("sort").querySelector("span").textContent = SORTS[key][0];
  setSelecting(false);
  reload();
}
$("sort").onclick = () => openMenu($("sort"), Object.entries(SORTS).map(([key, [label, name]]) => ({ label, icon: name, checked: lib.sort === key, run: () => setSort(key) })));
function setKind(kind) {
  document.querySelectorAll("#kinds button").forEach((x, i) => {
    x.setAttribute("aria-pressed", x.dataset.kind === kind);
    if (x.dataset.kind === kind) slide($("kinds"), i);
  });
  lib.kind = kind;
  setSelecting(false);
}
async function loadCollections() {
  let data;
  try { data = await api("collections"); } catch { return; }
  const cards = [["added", "Mới cất", "clock", "all", "added"], ["favorite", "Yêu thích", "heart", "favorite", "date"],
    ["video", "Video nặng", "play", "video", "size"], ["file", "File", "file", "file", "added"]];
  $("collections").replaceChildren(...(data.added.count ? cards.map(([key, label, name, kind, sort]) => {
    const c = data[key];
    const b = el("button", { className: `card ${key}`, onclick: () => { setKind(kind); setSort(sort); } });
    if (c.cover) b.append(el("img", { src: `/api/files/${c.cover}/thumb`, alt: "" }));
    b.append(icon(name), el("div", {}, el("strong", { textContent: label }), c.count ? `${num(c.count)} file, ${bytes(c.size)}` : "Chưa có file"));
    return b;
  }) : []));
}
function monthName(iso) {
  const [y, m] = iso.split("-");
  return `Tháng ${Number(m)}, ${y}`;
}
function renderEmpty() {
  const box = $("library-empty");
  box.hidden = lib.items.length > 0;
  if (!box.hidden) {
    box.replaceChildren();
    if (lib.trash) box.append(el("h2", { textContent: "Thùng rác đang trống" }));
    else if (lib.q || lib.kind !== "all") box.append(el("h2", { textContent: "Không có file nào khớp" }), el("p", { textContent: "Đổi từ khóa hoặc chọn loại Tất cả." }));
    else box.append(el("h2", { textContent: "Kho chưa có gì" }), el("p", { textContent: "Tải lên vài video nặng trước để iPhone có chỗ trống sớm nhất." }),
      el("button", { className: "primary", textContent: "Tải lên", onclick: () => show("upload") }));
  }
}
$("more").onclick = guard(() => load(false));
document.querySelectorAll("#kinds button").forEach((b) => (b.onclick = () => { setKind(b.dataset.kind); reload(); }));
let searchTimer;
$("search").oninput = (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { lib.q = e.target.value; setSelecting(false); reload(); }, 250);
};

/* Chọn nhiều file */
function markable(b) {
  b.append(el("span", { className: "mark" }, icon("check")));
  b.setAttribute("aria-pressed", "false");
}
function setSelecting(on) {
  lib.selecting = on;
  lib.picked.clear();
  $("select").textContent = on ? "Xong" : "Chọn";
  $("actions").hidden = !on;
  document.body.classList.toggle("selecting", on);
  document.querySelectorAll(".tile").forEach((b) => {
    b.querySelector(".mark")?.remove();
    b.removeAttribute("aria-pressed");
    if (on) markable(b);
  });
  updateActions();
}
function toggle(b, id) {
  lib.picked.has(id) ? lib.picked.delete(id) : lib.picked.add(id);
  b.setAttribute("aria-pressed", lib.picked.has(id));
  updateActions();
}
function updateActions() {
  const n = lib.picked.size;
  const size = lib.items.filter((i) => lib.picked.has(i.id)).reduce((s, i) => s + i.size, 0);
  $("picked").textContent = n ? `${n} file, ${bytes(size)}` : "Chạm để chọn";
  $("act-main").textContent = "Khôi phục";
  $("act-main").hidden = !lib.trash;
  $("act-danger").textContent = lib.trash ? "Xóa vĩnh viễn" : "Bỏ vào thùng rác";
  $("act-main").disabled = $("act-danger").disabled = !n;
}
const LAST_COPY = "File sẽ bị xóa khỏi máy tính và không lấy lại được. Nếu bạn đã xóa trên iPhone, đây có thể là bản cuối cùng.";
async function change(action, ids) {
  let count = 0;
  for (let i = 0; i < ids.length; i += 500) count += (await api(`files/${action}`, { ids: ids.slice(i, i + 500) })).count;
  const undo = action === "trash" && [() => guard(async () => {
    for (let i = 0; i < ids.length; i += 500) await api("files/restore", { ids: ids.slice(i, i + 500) });
    await load(true);
    loadCollections();
  })()];
  const tiles = ids.map((id) => document.querySelector(`.tile[data-id="${id}"]`)).filter(Boolean);
  if (tiles.length && !isCalm()) { tiles.forEach((t) => t.classList.add("gone")); await sleep(260); }
  toast({ trash: `Đã bỏ ${count} file vào thùng rác`, restore: `Đã khôi phục ${count} file`, purge: `Đã xóa vĩnh viễn ${count} file` }[action], undo && "Hoàn tác", undo && undo[0]);
  loadCollections();
  loadSide();
  setSelecting(false);
  await load(true);
}
$("select").onclick = () => setSelecting(!lib.selecting);
$("act-main").onclick = guard(() => change("restore", [...lib.picked]));
$("act-danger").onclick = guard(async () => {
  const ids = [...lib.picked];
  if (!lib.trash) return change("trash", ids);
  if (await ask(`Xóa vĩnh viễn ${ids.length} file?`, LAST_COPY, "Xóa vĩnh viễn")) await change("purge", ids);
});

/* ---- Xem file ---- */
let viewing = null, closing = false;

function openViewer(id, animate = false) {
  const i = lib.items.findIndex((x) => x.id === id);
  const item = (viewing = lib.items[i]);
  if (!item) return;
  const url = `/api/files/${id}/raw`;
  stopVideo();
  $("viewer").classList.remove("bare");
  $("v-name").textContent = item.name;
  $("v-info").textContent = `${dateTime(item.taken_at)}, ${bytes(item.size)}`;
  $("v-download").href = `${url}?download=1`;
  $("v-trash").replaceChildren(icon(lib.trash ? "back" : "trash"));
  $("v-trash").setAttribute("aria-label", lib.trash ? "Khôi phục" : "Bỏ vào thùng rác");
  $("v-heart").hidden = lib.trash;
  $("v-heart").setAttribute("aria-pressed", !!item.favorite);
  $("v-prev").disabled = i === 0;
  $("v-next").disabled = i === lib.items.length - 1;
  const fail = () => { if (viewing === item) $("v-stage").replaceChildren(el("p", { textContent: "Trình duyệt này không mở được định dạng của file. Bản gốc vẫn tải về được." })); };
  let node = el("p", { textContent: "Loại file này không xem trước được. Tải về để mở." });
  if (item.kind === "video") {
    node = el("video", { src: url, controls: true, playsInline: true, preload: "metadata", onerror: fail });
  } else if (item.kind === "photo") {
    // Hiện ảnh thu nhỏ ngay, thay bằng ảnh gốc khi tải xong.
    node = el("img", { src: item.has_thumb ? `/api/files/${id}/thumb` : url, alt: item.name, draggable: false });
    if (item.has_thumb) {
      const full = new Image();
      full.onload = () => { if (viewing === item) node.src = url; };
      full.onerror = () => { if (viewing === item) $("v-info").textContent += ", đang xem bản thu nhỏ"; };
      full.src = url;
    } else node.onerror = fail;
  }
  $("v-stage").replaceChildren(node);
  if (!$("viewer").open) $("viewer").showModal();
  if (animate) zoom(false);
}
/* Ảnh phóng ra từ ô trong lưới và thu về đúng ô đó. */
function zoom(out) {
  if (isCalm() || !viewing) return null;
  const tile = document.querySelector(`.tile[data-id="${viewing.id}"]`);
  const node = $("v-stage").firstElementChild;
  if (!node) return null;
  const r = tile?.getBoundingClientRect();
  let small = { opacity: 0, transform: "scale(.9)" };
  if (r && r.bottom > 0 && r.top < innerHeight) {
    const thumb = tile.querySelector("img");
    const ratio = thumb?.naturalWidth ? thumb.naturalWidth / thumb.naturalHeight : 1;
    const shortSide = Math.min(innerWidth, innerHeight * ratio, innerHeight, innerWidth / ratio);
    small = { opacity: out ? 0 : .3, transform: `translate(${r.left + r.width / 2 - innerWidth / 2}px, ${r.top + r.height / 2 - innerHeight / 2}px) scale(${r.width / shortSide})` };
  }
  const big = { opacity: 1, transform: "none" };
  const timing = out ? { duration: 260, easing: "cubic-bezier(.32, .72, 0, 1)", fill: "forwards" } : { duration: 520, easing: SPRING };
  const back = { background: "#0000" }, black = { background: "#000" };
  $("viewer").animate(out ? [black, back] : [back, black], { duration: 260, fill: out ? "forwards" : "none" });
  return node.animate(out ? [big, small] : [small, big], timing);
}
function stopVideo() {
  const v = $("v-stage").querySelector("video");
  if (v) { v.onerror = null; v.pause(); v.removeAttribute("src"); v.load(); }
}
function closeViewer(animate = false) {
  if (closing) return;
  const run = animate ? zoom(true) : null;
  if (!run) return $("viewer").close();
  closing = true;
  $("viewer").classList.add("bare");
  run.finished.catch(() => {}).then(() => { closing = false; $("viewer").close(); });
}
$("viewer").oncancel = (e) => { e.preventDefault(); closeViewer(true); };
$("viewer").onclose = () => {
  stopVideo();
  $("v-stage").replaceChildren();
  $("viewer").getAnimations().forEach((a) => a.cancel());
  viewing = null;
};
function step(d) {
  const next = lib.items[lib.items.indexOf(viewing) + d];
  if (!next || closing) return;
  openViewer(next.id);
  if (!isCalm()) $("v-stage").firstElementChild.animate(
    [{ transform: `translateX(${d * 60}px)`, opacity: .2 }, { transform: "none", opacity: 1 }], { duration: 420, easing: SPRING });
}
$("v-close").onclick = () => closeViewer(true);
$("v-prev").onclick = () => step(-1);
$("v-next").onclick = () => step(1);
$("viewer").onkeydown = (e) => {
  if (e.target.tagName === "VIDEO") return;
  if (e.key === "ArrowLeft") step(-1);
  if (e.key === "ArrowRight") step(1);
};
/* Chạm để ẩn nút, vuốt ngang để chuyển ảnh, vuốt xuống để đóng. */
let touch = null, swiped = false;
$("v-stage").ontouchstart = (e) => {
  swiped = false;
  touch = e.touches.length === 1 && e.target.tagName !== "VIDEO" && (window.visualViewport?.scale ?? 1) < 1.05 ? e.touches[0] : null;
};
$("v-stage").ontouchend = (e) => {
  if (!touch) return;
  const dx = e.changedTouches[0].clientX - touch.clientX, dy = e.changedTouches[0].clientY - touch.clientY;
  touch = null;
  if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) { swiped = true; step(dx < 0 ? 1 : -1); }
  else if (dy > 90 && dy > Math.abs(dx) * 1.5) { swiped = true; closeViewer(true); }
};
$("v-stage").onclick = (e) => { if (!swiped && e.target.tagName === "IMG") $("viewer").classList.toggle("bare"); swiped = false; };
$("v-heart").onclick = guard(async () => {
  const item = viewing;
  await setFavorite(item);
  if (viewing === item) $("v-heart").setAttribute("aria-pressed", !!item.favorite);
});
$("v-trash").onclick = guard(async () => {
  const id = viewing.id;
  closeViewer();
  await change(lib.trash ? "restore" : "trash", [id]);
});

/* ---- Tải lên ---- */
const CRC = new Uint32Array(256).map((_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n;
});
function crc32(data, crc) {
  crc = ~crc;
  for (let i = 0; i < data.length; i++) crc = CRC[(crc ^ data[i]) & 255] ^ (crc >>> 8);
  return ~crc >>> 0;
}
let uploading = false, stopping = false, request = null;
function stopUpload() {
  if (!uploading) return;
  stopping = true;
  request?.abort();
}
function sendChunk(id, offset, data, onProgress) {
  return new Promise((resolve, reject) => {
    if (stopping) return reject(new ApiError(-2, "Đã dừng"));
    const x = (request = new XMLHttpRequest());
    x.open("PUT", `/api/uploads/${id}?offset=${offset}`);
    x.timeout = 120000;
    x.upload.onprogress = (e) => onProgress(offset + e.loaded);
    x.onload = () => {
      if (x.status === 200) return resolve();
      let message = "Máy tính báo lỗi. Thử lại";
      try { message = JSON.parse(x.responseText).detail || message; } catch {}
      if (x.status === 401) showLogin();
      reject(new ApiError(x.status, message));
    };
    x.onerror = x.ontimeout = () => reject(new ApiError(0, "Mất kết nối với máy tính"));
    x.onabort = () => reject(new ApiError(-2, "Đã dừng"));
    x.send(data);
  });
}
async function readChunk(file, from, to) {
  try { return new Uint8Array(await file.slice(from, to).arrayBuffer()); }
  catch { throw new ApiError(-1, "iPhone không đọc được file này. Chọn lại file"); }
}
async function uploadOnce(file, batch, onProgress) {
  const up = await api("uploads", { name: file.name || "khong-ten", size: file.size, modified_ms: Math.max(0, Math.floor(file.lastModified || 0)) });
  let crc = 0, pos = 0;
  while (pos < file.size) {
    if (stopping) { await api(`uploads/${up.id}`, {}, "DELETE").catch(() => {}); throw new ApiError(-2, "Đã dừng"); }
    // Phần đã có trên máy tính vẫn được đọc lại để tính mã kiểm tra, nhưng không gửi lại.
    const end = Math.min(pos < up.offset ? Math.min(pos + up.chunk, up.offset) : pos + up.chunk, file.size);
    const data = await readChunk(file, pos, end);
    crc = crc32(data, crc);
    if (pos >= up.offset) {
      try { await sendChunk(up.id, pos, data, onProgress); }
      catch (e) { if (e.status === -2) await api(`uploads/${up.id}`, {}, "DELETE").catch(() => {}); throw e; }
    }
    pos = end;
    onProgress(pos);
  }
  return api(`uploads/${up.id}/finish`, { crc32: crc, batch_id: batch });
}
async function uploadFile(file, batch, onProgress) {
  for (let attempt = 0; ; attempt++) {
    try { return await uploadOnce(file, batch, onProgress); }
    catch (e) {
      if (![0, 409, 422].includes(e.status) || attempt >= 4) throw e;
      await sleep(1000 * 2 ** attempt);
    }
  }
}

async function uploadAll(files) {
  if (uploading || !files.length) return;
  uploading = true;
  stopping = false;
  document.querySelectorAll(".pick label").forEach((l) => l.classList.add("off"));
  document.querySelectorAll(".pick input").forEach((i) => (i.disabled = true));
  $("tips").hidden = true;
  const total = files.reduce((s, f) => s + f.size, 0);
  const rows = files.map((f) => {
    const state = el("span", { className: "state", textContent: bytes(f.size) });
    return { state, li: el("li", {}, el("span", { className: "name", textContent: f.name }), state) };
  });
  $("queue").replaceChildren(...rows.map((r) => r.li));

  const amount = el("p", { className: "amount", textContent: "0%" });
  const bar = el("progress", { max: 1, value: 0 });
  bar.setAttribute("aria-label", "Tiến độ tải lên");
  const line = el("p");
  const box = $("receipt");
  box.className = "receipt";
  box.setAttribute("aria-live", "off");
  box.replaceChildren(amount, bar, line, el("p", { textContent: "Chưa xóa gì trên iPhone lúc này." }),
    el("button", { className: "pill", textContent: "Dừng tải", onclick: (e) => { e.target.disabled = true; stopUpload(); } }));
  box.hidden = false;
  scrollTo(0, 0);

  let before = 0, okSize = 0, ok = 0, dup = 0, failed = 0;
  const left = new Set(files);
  try {
    const batch = (await api("batches", {})).id;
    for (const [i, file] of files.entries()) {
      if (stopping) break;
      line.textContent = `Đang tải file ${i + 1} trên ${files.length}`;
      const progress = (sent) => {
        const p = total ? Math.min(1, (before + Math.min(sent, file.size)) / total) : 0;
        amount.textContent = `${Math.floor(p * 100)}%`;
        bar.value = p;
        rows[i].state.textContent = sent >= file.size ? "Đang kiểm tra" : `${Math.floor((sent / file.size) * 100)}%`;
      };
      try {
        const r = await uploadFile(file, batch, progress);
        ok++; okSize += file.size; left.delete(file);
        rows[i].state.classList.add("ok");
        if (r.duplicate) dup++;
        rows[i].state.textContent = r.duplicate ? "Đã có sẵn" : "Đã cất";
      } catch (e) {
        failed++;
        rows[i].state.textContent = "Chưa cất";
        if (e.status !== -2) rows[i].li.append(el("span", { className: "bad", textContent: e.message }));
        if (e.status === 401) throw e;
      }
      before += file.size;
    }
  } catch (e) { toast(e.message); }
  finally {
    failed = files.length - ok;
    box.setAttribute("aria-live", "polite");
    box.className = failed ? "receipt" : "receipt done";
    const lines = [];
    if (ok && !failed) {
      const tick = icon("check");
      tick.setAttribute("class", "ok");
      lines.push(tick);
    }
    if (ok) lines.push(el("p", { className: "amount", textContent: bytes(okSize) }), el("h2", { textContent: `${ok} file đã nằm an toàn trên máy tính` }));
    if (dup) lines.push(el("p", { textContent: `${dup} file đã có sẵn trong kho nên không lưu thêm bản nữa.` }));
    if (failed) lines.push(el(ok ? "p" : "h2", { textContent: `${failed} file chưa cất được. Giữ lại trên iPhone và chọn lại để thử tiếp.` }));
    if (ok) lines.push(el("p", { textContent: `Từng file đã được so khớp với bản bạn chọn. Xem thử trong Thư viện, rồi xóa ${failed ? "các file ghi Đã cất hoặc Đã có sẵn" : "chúng"} trên iPhone và dọn mục Đã xóa gần đây.` }));
    if (failed) lines.push(el("button", { className: "pill", textContent: `Thử lại ${failed} file`, onclick: () => uploadAll([...left]) }));
    box.replaceChildren(...lines);
    if (ok) countUp(box.querySelector(".amount"), okSize);
    if (stopping) rows.forEach((r, i) => { if (left.has(files[i])) r.state.textContent = "Đã dừng"; });
    loadSide();
    uploading = false;
    document.querySelectorAll(".pick label").forEach((l) => l.classList.remove("off"));
    document.querySelectorAll(".pick input").forEach((i) => (i.disabled = false));
  }
}
function countUp(node, total) {
  if (isCalm()) return;
  const start = performance.now();
  (function tick(t) {
    const p = Math.min(1, Math.max(0, (t - start) / 700));
    node.textContent = bytes(p < 1 ? Math.round(total * (1 - (1 - p) ** 3)) : total);
    if (p < 1) requestAnimationFrame(tick);
  })(start);
}
/* Kéo thả từ máy tính */
const hasFiles = (e) => !$("shell").hidden && !document.querySelector("dialog[open]") && [...(e.dataTransfer?.types ?? [])].includes("Files");
addEventListener("dragover", (e) => { if (hasFiles(e)) { e.preventDefault(); $("drop").hidden = uploading; } });
addEventListener("dragleave", (e) => { if (!e.relatedTarget) $("drop").hidden = true; });
addEventListener("drop", (e) => {
  $("drop").hidden = true;
  if (!hasFiles(e)) return;
  e.preventDefault();
  const files = [...e.dataTransfer.files];
  show("upload");
  uploadAll(files);
});
for (const id of ["pick-media", "pick-file"]) $(id).onchange = (e) => {
  const files = [...e.target.files];
  uploadAll(files).finally(() => (e.target.value = ""));
};
addEventListener("beforeunload", (e) => { if (uploading) e.preventDefault(); });

/* ---- Kho ---- */
const KINDS = { photo: "Ảnh", video: "Video", file: "File khác" };
const usedOf = (s) => Object.keys(KINDS).reduce((t, k) => t + s.kinds[k].size, 0);
function ring(s, used) {
  const svg = document.createElementNS(SVG, "svg"), R = 54, C = 2 * Math.PI * R;
  svg.setAttribute("viewBox", "0 0 124 124");
  svg.setAttribute("class", "ring");
  svg.setAttribute("aria-hidden", "true");
  const arc = (cls, len, at) => {
    const c = document.createElementNS(SVG, "circle");
    for (const [k, v] of Object.entries({ cx: 62, cy: 62, r: R, class: cls })) c.setAttribute(k, v);
    if (at !== undefined) {
      c.setAttribute("stroke-dashoffset", -at);
      c.setAttribute("stroke-dasharray", `${isCalm() ? len : 0} ${C}`);
      if (!isCalm()) setTimeout(() => c.setAttribute("stroke-dasharray", `${len} ${C}`), 40);
    }
    svg.append(c);
  };
  arc("track");
  let at = 0;
  for (const k of Object.keys(KINDS)) {
    if (!s.kinds[k].size) continue;
    const len = (s.kinds[k].size / used) * C;
    arc(`r-${k}`, Math.max(len - 2, 1), at);
    at += len;
  }
  return svg;
}
const badge = (name, color) => el("span", { className: `badge ${color}` }, icon(name));
const loadStorage = guard(async () => {
  const [s, batches] = await Promise.all([api("stats"), api("batches")]);
  const used = usedOf(s);
  const legend = el("ul", { className: "legend" }, ...Object.entries(KINDS).map(([k, name]) =>
    el("li", {}, el("b", { className: `k-${k}` }), name, el("span", { textContent: `${num(s.kinds[k].count)} file, ${bytes(s.kinds[k].size)}` }))));
  $("usage").replaceChildren(el("div", { className: "ring-row" }, ring(s, used),
    el("div", { className: "ring-text" }, el("span", { textContent: "Đang cất" }), el("strong", { textContent: bytes(used) }),
      el("span", { className: "note", textContent: `Ổ đĩa còn trống ${bytes(s.disk_free)}` }))), legend);
  const t = s.kinds.trash;
  $("open-trash").replaceChildren(badge("trash", "c-gray"), el("span", { className: "label", textContent: "Thùng rác" }),
    el("span", { className: "note", textContent: t.count ? `${num(t.count)} file, ${bytes(t.size)}` : "Trống" }), icon("right"));
  $("batches").replaceChildren(...(batches.length ? batches.map((b) => el("li", {}, dateTime(b.created_at),
    el("span", { textContent: `${num(b.count)} file, ${bytes(b.size)}` }))) : [el("li", { textContent: "Chưa có đợt nào." })]));
  $("folder").textContent = `File nằm trong thư mục ${s.folder}. Hãy chép thư mục này sang ổ cứng rời để có bản thứ hai.`;
  renderSide(s);
  watchCheck();
});
function renderSide(s) {
  const used = usedOf(s), bar = el("span", { className: "bar" });
  for (const k of Object.keys(KINDS)) if (s.kinds[k].size) {
    const part = el("i", { className: `k-${k}` });
    part.style.flexGrow = s.kinds[k].size / used;
    bar.append(part);
  }
  $("side-usage").replaceChildren(el("strong", { textContent: `Đang cất ${bytes(used)}` }), bar, `Còn trống ${bytes(s.disk_free)}`);
}
async function loadSide() { try { renderSide(await api("stats")); } catch {} }

/* Kiểm tra kho */
let checkTimer;
function renderCheck(c) {
  const box = $("check");
  let text = "Đọc lại từng file để tìm file hỏng hoặc bị mất.";
  if (c.running) text = `Đã kiểm tra ${num(c.done)} trên ${num(c.total)} file`;
  else if (c.finished_at) text = c.bad.length ? `${num(c.bad.length)} file bị hỏng hoặc mất. Nếu còn trên iPhone, hãy tải lên lại để sửa.` : `${num(c.done)} file đều nguyên vẹn, lúc ${dateTime(c.finished_at)}`;
  const b = badge("shield", c.bad.length ? "c-red" : "c-green");
  if (c.running) b.classList.add("busy");
  box.replaceChildren(b, el("div", {}, "Kiểm tra kho", el("p", { textContent: text })),
    el("button", { className: "pill", textContent: c.running ? "Đang chạy" : "Kiểm tra", disabled: c.running, onclick: guard(async () => { renderCheck(await api("check", {})); watchCheck(); }) }));
  if (c.running) box.append(el("progress", { max: Math.max(1, c.total), value: c.done }));
  if (c.bad.length) box.append(el("ul", {}, ...c.bad.slice(0, 20).map((n) => el("li", { textContent: n }))));
}
async function watchCheck() {
  clearTimeout(checkTimer);
  if ($("view-storage").hidden || $("shell").hidden) return;
  try {
    const c = await api("check");
    renderCheck(c);
    if (c.running) checkTimer = setTimeout(watchCheck, 700);
  } catch (e) { if (e.status !== 401) toast(e.message); }
}

/* ---- Cài đặt ---- */
const loadSettings = guard(async () => {
  const { devices } = await api("stats");
  const others = Math.max(0, (devices ?? 1) - 1);
  $("devices").textContent = others ? `${others} thiết bị` : "Không có";
  $("others").disabled = !others;
  place = await api("storage");
  $("storage-now").textContent = place.folder;
});

/* Đổi nơi lưu */
let place = null;
$("open-storage").onclick = () => {
  if (!place) return loadSettings();
  if (!place.local) return toast("Chỉ đổi được trên máy tính. Mở http://localhost:8765 ở đó");
  if (uploading) return toast("Đang có file tải lên. Chờ xong rồi đổi nơi lưu");
  $("storage-form").reset();
  $("s-error").textContent = "";
  storageBusy(false);
  $("storage-sheet").showModal();
};
function storageBusy(on) {
  for (const id of ["s-folder", "s-pick", "s-go", "s-cancel"]) $(id).disabled = on;
  $("s-progress").hidden = !on;
}
$("storage-sheet").oncancel = (e) => { if ($("s-cancel").disabled) e.preventDefault(); };
$("s-cancel").onclick = () => $("storage-sheet").close();
$("s-pick").onclick = async () => {
  $("s-error").textContent = "";
  $("s-pick").disabled = true;
  $("s-pick").textContent = "Chọn trong cửa sổ vừa mở";
  try {
    const { folder } = await api("storage/pick", {});
    if (folder) $("s-folder").value = folder;
  } catch (e) { $("s-error").textContent = e.message; }
  $("s-pick").disabled = false;
  $("s-pick").textContent = "Chọn thư mục";
};
$("storage-form").onsubmit = async (e) => {
  e.preventDefault();
  const folder = $("s-folder").value.trim();
  $("s-error").textContent = "";
  storageBusy(true);
  const bar = $("s-progress").querySelector("progress"), text = $("s-progress").querySelector("p");
  bar.removeAttribute("value");
  text.textContent = "Đang chuyển kho. Đừng đóng cửa sổ đen.";
  try {
    const { folder: target } = await api("storage", { folder });
    let s, lost = 0;
    do {
      await sleep(400);
      // Lúc đổi sang database mới có thể lỡ một nhịp, nên thử lại vài lần.
      try { s = await api("storage"); lost = 0; } catch (err) { if (err.status === 401 || ++lost > 10) throw err; continue; }
      if (s.total) { bar.max = s.total; bar.value = s.done; text.textContent = `Đã chép và so khớp ${bytes(s.done)} trên ${bytes(s.total)}`; }
    } while (!s || s.running);
    if (s.error) throw new ApiError(0, s.error);
    $("storage-sheet").close();
    await loadSettings();
    if (s.old_folder) await ask("Đã chuyển kho", `Kho mới: ${target}. Bản cũ vẫn còn ở ${s.old_folder}. Xem thử ảnh ở kho mới rồi hãy tự xóa bản cũ.`, "", "Đã hiểu");
    else toast("Đã chuyển kho sang thư mục mới");
  } catch (err) { $("s-error").textContent = err.message; }
  storageBusy(false);
};
$("others").onclick = guard(async () => {
  if (!await ask("Đăng xuất thiết bị khác?", "Các thiết bị đó cần nhập lại mật khẩu. Thiết bị này vẫn đăng nhập.", "Đăng xuất")) return;
  const { count } = await api("logout-others", {});
  toast(`Đã đăng xuất ${count} thiết bị`);
  loadSettings();
});
$("open-password").onclick = () => { $("password-form").reset(); $("p-error").textContent = ""; $("password-sheet").showModal(); };
$("p-cancel").onclick = () => $("password-sheet").close();
$("password-form").onsubmit = async (e) => {
  e.preventDefault();
  if ($("p-new").value !== $("p-again").value) return ($("p-error").textContent = "Hai lần nhập mật khẩu mới không giống nhau");
  try {
    await api("password", { current: $("p-current").value, new: $("p-new").value });
    $("password-sheet").close();
    $("password-form").reset();
    toast("Đã đổi mật khẩu");
    loadSettings();
  } catch (err) { $("p-error").textContent = err.message; }
};

/* Hướng dẫn lần đầu */
const GUIDE = [
  ["play", "Tải video nặng trước", "Chọn vài video dài nhất, mỗi đợt dưới 1 GB. Đây là cách trống chỗ nhanh nhất."],
  ["shield", "Chờ dấu Đã cất", "Kho so từng file với bản trên iPhone. Chưa thấy Đã cất thì chưa xóa."],
  ["trash", "Xóa trên iPhone", "Xóa file đã cất trong app Ảnh, rồi dọn mục Đã xóa gần đây để lấy lại dung lượng."],
];
let page = 0;
function openGuide() { page = 0; renderGuide(); $("guide").showModal(); }
function renderGuide(move) {
  const [name, title, text] = GUIDE[page];
  $("g-icon").setAttribute("href", `#i-${name}`);
  $("g-title").textContent = title;
  $("g-text").textContent = text;
  [...$("g-dots").children].forEach((d, i) => d.classList.toggle("on", i === page));
  $("g-next").textContent = page < GUIDE.length - 1 ? "Tiếp tục" : "Tải lên ngay";
  if (!move || isCalm()) return;
  $("g-body").animate([{ transform: "translateX(48px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 480, easing: SPRING });
  $("g-icon").parentElement.animate([{ transform: "scale(.4) rotate(-20deg)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 600, easing: SPRING });
}
$("g-next").onclick = () => {
  if (page < GUIDE.length - 1) { page++; return renderGuide(true); }
  $("guide").close();
  show("upload");
};
$("g-skip").onclick = () => $("guide").close();
$("guide").onclose = () => prefs.set("guide", "seen");
$("open-guide").onclick = openGuide;
$("empty-trash").onclick = guard(async () => {
  if (!await ask("Dọn sạch thùng rác?", "Mọi file trong thùng rác sẽ bị xóa khỏi máy tính và không lấy lại được.", "Xóa vĩnh viễn")) return;
  const { count } = await api("trash/empty", {});
  toast(`Đã xóa vĩnh viễn ${count} file`);
  setSelecting(false);
  await load(true);
  loadSide();
});
$("open-trash").onclick = () => show("library", true);

api("stats").then(enter, (e) => { if (e.status !== 401) toast(e.message); showLogin(); });

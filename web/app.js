// Інтерфейс до Expense Tracker API. Весь обмін даними – через fetch() з заголовком X-API-Key.
// Адресу API можна підмінити параметром ?api=http://127.0.0.1:8000 (для локальної розробки).
const API = new URLSearchParams(location.search).get("api")
  || "https://api.vasyl-kurliatovych.politechlinux.webuniverseua.com";
const $ = (id) => document.getElementById(id);
let categories = [];

// ---------- Запити до API ----------

async function api(path, options = {}) {
  const res = await fetch(API + path, {
    ...options,
    headers: { "X-API-Key": localStorage.getItem("apiKey") || "", "Content-Type": "application/json" },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const left = res.headers.get("X-RateLimit-Remaining");
  if (left !== null) $("limit").textContent = `Залишок запитів цієї хвилини: ${left}`;
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401) logout();
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new Error(`${res.status}: ${detail || res.statusText}`);
  }
  return data;
}

function show(text, ok = false) {
  const m = $("msg");
  m.textContent = text; m.className = ok ? "ok" : ""; m.hidden = false;
  clearTimeout(show.t); show.t = setTimeout(() => (m.hidden = true), 4000);
}
const guard = (fn) => async (e) => { e?.preventDefault(); try { await fn(e); } catch (err) { show(err.message); } };
const money = (v, cur = "UAH") => Number(v).toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " " + cur;
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------- Вхід ----------

async function login() {
  $("app").hidden = false; $("logout").hidden = false; $("key").hidden = true; $("saveKey").hidden = true;
  await loadCategories();
  await refresh();
  loadRates();
}

function logout() {
  localStorage.removeItem("apiKey");
  $("app").hidden = true; $("logout").hidden = true; $("key").hidden = false; $("saveKey").hidden = false;
}

$("saveKey").onclick = guard(async () => {
  localStorage.setItem("apiKey", $("key").value.trim());
  const me = await api("/me");              // 401 => ключ невірний
  $("key").value = "";
  show(`Вітаємо, ${me.name}!`, true);
  await login();
});
$("logout").onclick = logout;

// ---------- Категорії ----------

async function loadCategories() {
  categories = await api("/categories");
  const opt = (c) => `<option value="${c.id}">${esc(c.name)}${c.kind === "income" ? " (дохід)" : ""}</option>`;
  $("txCat").innerHTML = categories.map(opt).join("");
  $("budCat").innerHTML = categories.filter((c) => c.kind === "expense").map(opt).join("");
  $("cats").innerHTML = categories.map((c) =>
    `<li><span class="${c.kind}">${esc(c.name)}</span><button class="x" data-cat="${c.id}" title="Видалити">✕</button></li>`).join("");
}

$("catForm").onsubmit = guard(async () => {
  await api("/categories", { method: "POST", body: { name: $("catName").value, kind: $("catKind").value } });
  $("catName").value = "";
  await loadCategories();
});

$("cats").onclick = guard(async (e) => {
  const id = e.target.dataset.cat;
  if (!id || !confirm("Видалити категорію?")) return;
  await api(`/categories/${id}`, { method: "DELETE" });
  await loadCategories(); await refresh();
});

// ---------- Транзакції, звіт, бюджети ----------

function monthRange() {
  const m = $("month").value;
  const [y, mm] = m.split("-").map(Number);
  const last = new Date(y, mm, 0).getDate();
  return [m, `${m}-01`, `${m}-${String(last).padStart(2, "0")}`];
}

async function refresh() {
  const [month, from, to] = monthRange();
  const cur = $("repCur").value;
  const [txs, rep, buds] = await Promise.all([
    api(`/transactions?date_from=${from}&date_to=${to}&limit=500`),
    api(`/reports/monthly?month=${month}&currency=${cur}`),
    api(`/budgets?month=${month}`),
  ]);

  $("income").textContent = money(rep.income, cur);
  $("expense").textContent = money(rep.expense, cur);
  $("balance").textContent = money(rep.balance, cur);
  $("balance").className = rep.balance < 0 ? "expense" : "income";

  $("txs").innerHTML = txs.map((t) => `<tr>
      <td>${t.date}</td><td>${esc(t.category)}</td>
      <td class="num ${t.kind}">${t.kind === "income" ? "+" : "−"}${money(t.amount, t.currency)}</td>
      <td>${esc(t.note)}</td><td><button class="x" data-tx="${t.id}" title="Видалити">✕</button></td></tr>`).join("")
    || `<tr><td colspan="5" class="muted">Немає транзакцій</td></tr>`;

  const exp = rep.by_category.filter((c) => c.kind === "expense");
  const max = Math.max(...exp.map((c) => c.total), 1);
  $("byCat").innerHTML = exp.map((c) => `
      <div class="budget-head"><span>${esc(c.category)}</span><span>${money(c.total, cur)}</span></div>
      <div class="bar"><i style="width:${(c.total / max) * 100}%"></i></div>`).join("") || `<p class="muted">Немає витрат</p>`;

  $("budgets").innerHTML = buds.map((b) => `
      <div class="budget-head"><span>${esc(b.category)}</span>
        <span>${money(b.spent)} / ${money(b.amount)} <button class="x" data-bud="${b.id}" title="Видалити">✕</button></span></div>
      <div class="bar ${b.exceeded ? "over" : ""}"><i style="width:${Math.min(100, (b.spent / b.amount) * 100)}%"></i></div>`).join("")
    || `<p class="muted">Бюджетів на цей місяць немає</p>`;
}

$("txForm").onsubmit = guard(async () => {
  await api("/transactions", { method: "POST", body: {
    category_id: Number($("txCat").value), amount: Number($("txAmount").value),
    currency: $("txCur").value, date: $("txDate").value, note: $("txNote").value } });
  $("txAmount").value = ""; $("txNote").value = "";
  await refresh();
});

$("txs").onclick = guard(async (e) => {
  const id = e.target.dataset.tx;
  if (!id) return;
  await api(`/transactions/${id}`, { method: "DELETE" });
  await refresh();
});

$("budForm").onsubmit = guard(async () => {
  await api("/budgets", { method: "PUT", body: {
    category_id: Number($("budCat").value), month: $("month").value, amount: Number($("budAmount").value) } });
  $("budAmount").value = "";
  await refresh();
});

$("budgets").onclick = guard(async (e) => {
  const id = e.target.dataset.bud;
  if (!id) return;
  await api(`/budgets/${id}`, { method: "DELETE" });
  await refresh();
});

$("month").onchange = guard(refresh);
$("repCur").onchange = guard(refresh);

// ---------- Курси і конвертер ----------

async function loadRates() {
  const r = await api("/rates?currencies=USD,EUR,PLN");
  $("rates").textContent = `НБУ на ${r.date}: ` + Object.entries(r.rates).map(([c, v]) => `${c} ${v.toFixed(2)} ₴`).join(" · ");
}

$("convForm").onsubmit = guard(async () => {
  const r = await api(`/convert?amount=${$("cvAmount").value}&from=${$("cvFrom").value}&to=${$("cvTo").value}`);
  $("cvResult").textContent = `${money(r.amount, r.from)} = ${money(r.result, r.to)}`;
});

// ---------- Старт ----------

const today = new Date().toISOString().slice(0, 10);
$("month").value = today.slice(0, 7);
$("txDate").value = today;
$("docs").href = API + "/docs";
fetch(API + "/version").then((r) => r.json())
  .then((v) => ($("ver").textContent = `API ${v.version} (${v.git_commit})`))
  .catch(() => ($("ver").textContent = "API недоступне"));
if (localStorage.getItem("apiKey")) guard(login)();

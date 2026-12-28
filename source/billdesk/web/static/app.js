"use strict";
const $ = (id) => document.getElementById(id);
const NAMES = { KE: "K-Electric", LESCO: "LESCO", IESCO: "IESCO" };
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const TYPES = { fpa: "FPA", gst: "GST" };
let cases = [], detail = null, selected = null, zoom = 1, timer = null, turn = 0;

// ---- helpers: page text always goes in as text, never as HTML ----
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}
function svg(tag, props = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}
async function api(path, options = {}) {
  let response;
  try { response = await fetch(path, options); }
  catch { throw new Error("The app isn't responding. Check that it is still running in the terminal."); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { const error = new Error(data.error || "Something went wrong. Try again."); error.data = data; throw error; }
  return data;
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const number = (v) => Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 });
const amount = (v) => Number(v).toLocaleString("en-US", { minimumFractionDigits: Number.isInteger(Number(v)) ? 0 : 2, maximumFractionDigits: 2 });
const pkr = (v) => `${v < 0 ? "-" : ""}PKR ${amount(Math.abs(v))}`;
const monthName = (m, short) => m ? `${short ? MONTHS[m.slice(5) - 1].slice(0, 3) : MONTHS[m.slice(5) - 1]} ${m.slice(0, 4)}` : "month not read";
const dateName = (d) => d ? `${Number(d.slice(8))} ${MONTHS[d.slice(5, 7) - 1].slice(0, 3)} ${d.slice(0, 4)}` : null;
const typeName = (t) => TYPES[t] || (t[0].toUpperCase() + t.slice(1)).replaceAll("_", " ");
const statusClass = (s) => (s === "Ready" ? "ready" : "review");
function say(text) { $("message").textContent = text || ""; $("message").hidden = !text; }
async function busy(button, words, work) {
  const label = button.textContent;
  button.disabled = true; button.textContent = words;
  try { await work(); } finally { button.disabled = false; button.textContent = label; }
}

// ---- cases ----
async function refresh() {
  clearTimeout(timer);
  try {
    const data = await api("/api/cases");
    cases = data.cases;
    $("notice").textContent = data.notice || ""; $("notice").hidden = !data.notice;
    drawCases();
    const now = cases.find((c) => c.id === selected);
    if (now && (!detail || detail.id !== now.id || detail.state !== now.state)) await openCase(selected);
    if (!now && cases.length) await openCase(cases.at(-1).id);
    if (!cases.length) { selected = detail = null; drawBill(); }
  } catch (error) { say(error.message); }
  if (cases.some((c) => c.state === "reading")) timer = setTimeout(refresh, 2000);
}
function visibleCases() {
  const status = $("f-status").value, provider = $("f-provider").value, sort = $("f-sort").value;
  const list = cases.filter((c) => (!status || c.status === status || c.state === status) && (!provider || c.provider === provider)).reverse();
  if (sort === "due") list.sort((a, b) => (a.due_date || "9999").localeCompare(b.due_date || "9999"));
  if (sort === "payable") list.sort((a, b) => (b.payable ?? -Infinity) - (a.payable ?? -Infinity));
  return list;
}
function drawCases() {
  const focus = document.activeElement?.dataset?.key;
  const shown = visibleCases();
  $("case-list").replaceChildren(...shown.map((c) => {
    const open = el("button", { class: "open", type: "button", "data-key": `open-${c.id}`, onclick: () => { say(""); openCase(c.id); } });
    if (c.id === selected) open.setAttribute("aria-current", "true");
    if (c.state === "done") {
      open.append(el("strong", {}, `${NAMES[c.provider]}, ${monthName(c.bill_month, true)}`),
        el("span", { class: "amount" }, c.payable === null ? "Amount not read" : pkr(c.payable)),
        el("span", {}, c.due_date ? `due ${dateName(c.due_date)}` : "Due date not read"),
        el("span", { class: statusClass(c.status) }, c.status));
    } else {
      open.append(el("strong", {}, c.filename), c.state === "reading" ? el("span", {}, "Reading…") : el("span", { class: "failed" }, c.error));
    }
    const buttons = el("div", { class: "case-buttons" });
    if (c.state === "failed") buttons.append(el("button", { type: "button", "data-key": `again-${c.id}`, onclick: () => again(c.id) }, "Read again"));
    buttons.append(el("button", { type: "button", "data-key": `del-${c.id}`, "aria-label": `Delete ${c.filename}`, onclick: () => remove(c) }, "Delete"));
    return el("li", { class: c.id === selected ? "selected" : "" }, open, buttons);
  }));
  $("no-cases").hidden = shown.length > 0;
  $("no-cases").textContent = cases.length ? "No cases match these filters." : "Add a customer's bill to start. PNG or JPG, one or more at a time.";
  if (focus) document.querySelector(`[data-key="${focus}"]`)?.focus();
}
async function again(id) { try { await post(`/api/cases/${id}/reread`); say(""); } catch (e) { say(e.message); } refresh(); }
async function remove(c) {
  if (!confirm(`Delete ${c.filename}? This removes its image and figures from this computer.`)) return;
  try { await api(`/api/cases/${c.id}`, { method: "DELETE" }); } catch (e) { say(e.message); }
  if (selected === c.id) selected = detail = null;
  refresh();
}
async function upload(files) {
  if (!files.length) return;
  const form = new FormData();
  for (const file of files) form.append("bills", file);
  let result;
  await busy($("add"), "Adding…", async () => {
    try { result = await api("/api/cases", { method: "POST", body: form }); }
    catch (error) { result = error.data?.rejected ? error.data : null; if (!result) say(error.message); }
  });
  if (result) {
    say(result.rejected.map((r) => `${r.filename}: ${r.error}`).join("\n"));
    if (result.added?.length) { selected = result.added[0]; detail = null; }
  }
  $("files").value = "";
  refresh();
}
async function openCase(id) {
  const mine = ++turn, changed = selected !== id || !detail;
  selected = id;
  let data;
  try { data = await api(`/api/cases/${id}`); } catch (error) { say(error.message); return; }
  if (mine !== turn) return;                       // another case was opened meanwhile
  detail = data;
  if (changed) {
    for (const box of ["answer-box", "reply-box", "urdu-box"]) $(box).hidden = true;
    $("question").value = $("standard").value = $("ask-error").textContent = $("reply-error").textContent = "";
    $("covered").checked = false; setZoom(1);
  }
  drawCases(); drawBill();
}

// ---- the open bill ----
function drawBill() {
  const ready = detail?.state === "done";
  $("bill").hidden = !detail; $("work").hidden = !detail; $("tabs").hidden = !ready;
  if (!detail) return;
  drawImage();
  drawSummary();
  if (ready) { drawChecks(); drawDetails(); drawUsage(); }
}
function drawImage() {
  const source = `/api/cases/${detail.id}/image${$("covered").checked ? "?covered=1" : ""}`;
  if ($("image").getAttribute("src") !== source) {
    $("image").src = source;
    $("image").alt = `Bill image, ${detail.filename}`;
    $("boxes").replaceChildren(); $("locate-note").textContent = "";
  }
}
function setZoom(value) { zoom = Math.min(5, Math.max(1, value)); $("sheet").style.width = `${zoom * 100}%`; }
function meter(value) {
  const [whole, paisa] = Math.abs(value).toFixed(2).split(".");
  const wheel = el("span", { class: "meter", role: "img", "aria-label": `${value < 0 ? "minus " : ""}PKR ${amount(Math.abs(value))}` });
  if (value < 0) wheel.append(el("span", { class: "mark" }, "−"));
  [...whole].forEach((d, i) => {
    if (i && (whole.length - i) % 3 === 0) wheel.append(el("span", { class: "mark" }, ","));
    wheel.append(el("span", {}, d));
  });
  wheel.append(el("span", { class: "mark" }, "."), ...[...paisa].map((d) => el("span", { class: "paisa" }, d)));
  return wheel;
}
function drawSummary() {
  const box = $("summary");
  if (detail.state !== "done") {
    box.replaceChildren(el("h2", {}, detail.filename), detail.state === "reading"
      ? el("p", { role: "status" }, "Reading… This can take a minute or two for each bill.")
      : el("p", { class: "error" }, detail.error));
    return;
  }
  const l = detail.level1;
  const due = l.due_date ? `by ${dateName(l.due_date)}` : "(due date not read)";
  box.replaceChildren(...[
    el("div", { class: "head" }, el("h2", {}, `${NAMES[l.provider]}, ${monthName(l.bill_month)}`), el("span", { class: statusClass(detail.status) }, detail.status)),
    l.payable_within_due_date === null ? el("p", {}, "Amount payable: not on the bill")
      : el("div", { class: "pay" }, meter(l.payable_within_due_date), el("span", {}, l.payable_within_due_date > 0 ? `PKR to pay ${due}` : l.payable_within_due_date < 0 ? "PKR, a credit. Nothing to pay." : "Nothing to pay.")),
    el("p", { class: "small" }, l.payable_after_due_date === null ? "After due date: no amount printed" : `After due date: PKR ${amount(l.payable_after_due_date)}`),
    detail.reasons.length ? el("p", { class: "review" }, `Why: ${detail.reasons.join(". ")}.`) : null,
  ].filter(Boolean));
}
function table(caption, head, rows) {
  return el("table", {}, el("caption", {}, caption),
    el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col", class: h.num ? "num" : "" }, h.text ?? h)))), el("tbody", {}, ...rows));
}
function drawChecks() {
  const tone = { "Match": "ready", "Doesn't match": "failed", "Can't check": "review" };
  $("p-check").replaceChildren(
    el("p", { class: "small" }, "These checks compare the printed figures. They never change them."),
    table("Bill check", ["Check", "Result", "Numbers compared"], detail.checks.map((c) => el("tr", {},
      el("th", { scope: "row" }, c.name), el("td", { class: tone[c.result] }, c.result),
      el("td", {}, c.compared, c.note ? el("div", { class: "small" }, c.note) : null)))));
}

// Level 1 field: [label, how to show it, name of the same value in the reading]
const FIELDS = [
  ["Reading details", [["tariff", "Tariff", String, "tariff"], ["sanctioned_load_kw", "Sanctioned load (kW)", number, "sanctioned_load"], ["bill_month", "Bill month", (v) => monthName(v), "bill_month"],
    ["reading_date", "Reading date", dateName, "reading_date"], ["issue_date", "Issue date", dateName, "issue_date"], ["due_date", "Due date", dateName, "due_date"],
    ["previous_reading", "Previous reading", number, "registers[0].previous"], ["current_reading", "Current reading", number, "registers[0].current"], ["units_consumed", "Units consumed", number, "units_consumed"]]],
  ["Amounts (PKR)", [["total_charges", "Total charges", amount, "charges_subtotal"], ["total_taxes", "Total taxes", amount, "taxes_subtotal"], ["current_bill", "Current bill", amount, "current_bill"],
    ["arrears", "Arrears", amount, "arrears"], ["payable_within_due_date", "Payable by due date", amount, "payable_within_due_date"], ["payable_after_due_date", "Payable after due date", amount, "late_payment"]]],
];
function valueCell(value, show, path, numeric) {
  const flagged = detail.disagreed.concat(detail.unsettled).some((p) => p === path || p.startsWith(path + "[") || p.startsWith(path + "."));
  const cell = el("td", { class: numeric ? "num" : "" }, value === null ? el("span", { class: "absent" }, "Not on the bill")
    : el("button", { class: "value", type: "button", title: "Show on the bill", onclick: () => locate(value) }, show(value)));
  if (flagged) cell.append(" ", el("span", { class: "tag" }, "Check this value"));
  return cell;
}
function placeName(path) {
  const names = { registers: "Meter row", charge_lines: "Charge line", tax_lines: "Tax line", late_payment: "Late payment step", fuel_adjustments: "Fuel adjustment", payments: "Payment row", charges_subtotal: "total charges", taxes_subtotal: "total taxes" };
  let m = path.match(/^history\[(.+?)\](?:\.(.+))?$/);
  if (m) return `Usage history, ${monthName(m[1])}${m[2] ? `, ${m[2]}` : ""}`;
  m = path.match(/^(\w+)(?:\[(\d+)\])?(?:\.(\w+))?$/);
  if (!m) return path;
  const base = names[m[1]] || m[1].replaceAll("_", " ");
  if (m[3] === "length") return `${base}s: how many there are`;
  const text = base + (m[2] ? ` ${Number(m[2]) + 1}` : "") + (m[3] ? `, ${m[3].replaceAll("_", " ")}` : "");
  return text[0].toUpperCase() + text.slice(1);
}
function flagList(title, paths) {
  return paths.length ? el("div", { class: "flags" }, el("strong", {}, title), el("ul", {}, ...paths.map((p) => el("li", {}, placeName(p))))) : null;
}
function drawDetails() {
  const l = detail.level1;
  const sure = detail.disagreed.filter((p) => !detail.unsettled.includes(p));
  const lines = (name, rows, path) => rows.length
    ? table(name, ["Printed label", "Type", { text: "PKR", num: true }], rows.map((r, i) => el("tr", {}, el("th", { scope: "row" }, r.label), el("td", {}, typeName(r.type)), valueCell(r.amount, amount, `${path}[${i}]`, true))))
    : table(name, ["Printed label"], [el("tr", {}, el("td", { class: "absent" }, "No separate lines on the bill"))]);
  $("p-details").replaceChildren(...[
    flagList("These couldn't be read with confidence, so they are left blank or need checking:", detail.unsettled),
    flagList("These were read, but not clearly the first time. Check them against the image:", sure),
    el("p", { class: "small" }, "Select a value to outline it on the bill."),
    ...FIELDS.map(([caption, rows]) => table(caption, ["Field", { text: "Value", num: true }], rows.map(([key, label, show, path]) => el("tr", {}, el("th", { scope: "row" }, label), valueCell(l[key], show, path, true))))),
    lines("Charges", detail.charge_lines, "charge_lines"), lines("Taxes", detail.tax_lines, "tax_lines"),
  ].filter(Boolean));
}
async function locate(value) {
  const id = detail.id;
  $("boxes").replaceChildren(); $("locate-note").textContent = "Looking for this value on the image…";
  try {
    const { boxes } = await api(`/api/cases/${id}/locate?value=${encodeURIComponent(value)}`);
    if (detail?.id !== id) return;
    $("boxes").replaceChildren(...boxes.map((b) => el("div", { class: "box", style: `left:${b.x * 100}%;top:${b.y * 100}%;width:${b.w * 100}%;height:${b.h * 100}%` })));
    $("locate-note").textContent = boxes.length ? (boxes.length > 1 ? `This value is printed in ${boxes.length} places.` : "") : "Couldn't find this value on the image. Check it by eye.";
    if (boxes.length) {
      $("viewport").scrollTop = boxes[0].y * $("sheet").offsetHeight - $("viewport").clientHeight / 2;
      $("viewport").scrollLeft = boxes[0].x * $("sheet").offsetWidth - $("viewport").clientWidth / 2;
    }
  } catch (error) { $("locate-note").textContent = error.message; }
}

// ---- usage ----
function drawUsage() {
  const rows = detail.history.filter((h) => h.units !== null);
  if (!rows.length) { $("p-usage").replaceChildren(el("p", {}, "The bill shows no usage history that could be read.")); return; }
  const unusual = rows.filter((r) => r.unusual);
  const cell = (v) => el("td", { class: "num" }, v === null || v === undefined ? "–" : amount(v));
  $("p-usage").replaceChildren(...[
    el("h3", {}, "Units by month"), chart(rows),
    el("p", { class: "small" }, `This month is black.${unusual.length ? ` Unusual compared with the other months: ${unusual.map((r) => monthName(r.month)).join(", ")}.` : ""}`),
    detail.units_note ? el("p", { class: "small" }, detail.units_note) : null,
    table("Printed months", ["Month", { text: "Units", num: true }, { text: "Bill (PKR)", num: true }, { text: "Payment (PKR)", num: true }],
      detail.history.map((h) => el("tr", {}, el("th", { scope: "row" }, monthName(h.month), h.current ? " (this bill)" : "", h.unusual ? " " : "", h.unusual ? el("span", { class: "tag" }, "Unusual") : null), cell(h.units), cell(h.bill), cell(h.payment)))),
  ].filter(Boolean));
}
function chart(rows) {
  const W = 560, H = 240, left = 46, right = 6, top = 22, bottom = 40;
  const values = rows.map((r) => Number(r.units)), high = Math.max(0, ...values), low = Math.min(0, ...values);
  const rough = (high - low || 1) / 4, power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough);
  const max = Math.ceil(high / step) * step, min = Math.floor(low / step) * step;
  const y = (v) => top + (max - v) / (max - min || 1) * (H - top - bottom);
  const slot = (W - left - right) / rows.length, width = Math.min(26, slot - 4);
  const tip = el("div", { class: "tip", hidden: "" });
  const picture = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": "Units by month. The table below has the same figures." });
  for (let v = min; v <= max + step / 2; v += step)
    picture.append(svg("line", { x1: left, x2: W - right, y1: y(v), y2: y(v), class: Math.abs(v) < step / 2 ? "base" : "grid" }), svg("text", { x: left - 6, y: y(v) + 4, "text-anchor": "end" }, number(Math.round(v * 100) / 100)));
  rows.forEach((r, i) => {
    const v = values[i], x = left + slot * i + (slot - width) / 2, size = Math.abs(y(v) - y(0)), round = Math.min(4, size), middle = x + width / 2;
    const end = y(v), base = y(0), dir = v >= 0 ? 1 : -1;
    const group = svg("g", { class: r.current ? "current" : "", tabindex: 0, role: "img", "aria-label": `${monthName(r.month)}: ${number(v)} units${r.unusual ? ", unusual" : ""}` });
    group.append(svg("rect", { class: "hit", x: left + slot * i, y: top, width: slot, height: H - top - bottom }),
      svg("path", { class: "bar", d: `M${x},${base}V${end + dir * round}Q${x},${end} ${x + round},${end}H${x + width - round}Q${x + width},${end} ${x + width},${end + dir * round}V${base}Z` }));
    if (r.current || r.unusual) group.append(svg("text", { class: "strong", x: middle, y: v >= 0 ? end - 5 : end + 14, "text-anchor": "middle" }, number(v) + (r.unusual ? "*" : "")));
    group.append(svg("text", { x: middle, y: H - 22, "text-anchor": "middle" }, monthName(r.month, true).slice(0, 3)));
    if (i === 0 || r.month.endsWith("-01")) group.append(svg("text", { x: middle, y: H - 6, "text-anchor": "middle" }, r.month.slice(0, 4)));
    const show = () => { tip.textContent = `${monthName(r.month)}: ${number(v)} units`; tip.style.left = `${Math.min(84, Math.max(16, middle / W * 100))}%`; tip.style.top = `${Math.min(end, base) / H * 100}%`; tip.hidden = false; };
    const hide = () => { tip.hidden = true; };
    group.addEventListener("mouseenter", show); group.addEventListener("focus", show); group.addEventListener("mouseleave", hide); group.addEventListener("blur", hide);
    picture.append(group);
  });
  return el("div", { class: "chart" }, picture, tip);
}

// ---- questions and replies ----
async function ask(event) {
  event.preventDefault();
  const id = detail.id, question = $("question").value.trim();
  $("ask-error").textContent = "";
  if (!question) { $("ask-error").textContent = "Type or choose a question first."; return; }
  await busy(event.submitter || $("ask").querySelector("button"), "Answering…", async () => {
    try {
      const data = await post(`/api/cases/${id}/ask`, { question });
      if (detail?.id !== id) return;
      $("answer").textContent = data.answer; $("estimate").hidden = !data.estimate;
      $("answer-box").hidden = false; $("reply-box").hidden = $("urdu-box").hidden = true;
    } catch (error) { if (detail?.id === id) { $("ask-error").textContent = error.message; $("answer-box").hidden = $("reply-box").hidden = true; } }
  });
}
async function draft() {
  const id = detail.id;
  try {
    const { reply } = await post(`/api/cases/${id}/reply`, { answer: $("answer").textContent });
    if (detail?.id !== id) return;
    $("reply").value = reply; $("reply-error").textContent = ""; $("urdu-box").hidden = true; $("reply-box").hidden = false; $("reply").focus();
  } catch (error) { $("ask-error").textContent = error.message; }
}
async function translate() {
  const id = detail.id;
  $("reply-error").textContent = ""; $("urdu-box").hidden = true;
  await busy($("translate"), "Translating…", async () => {
    try { const { urdu } = await post(`/api/cases/${id}/urdu`, { reply: $("reply").value }); if (detail?.id === id) { $("urdu").value = urdu; $("urdu-box").hidden = false; } }
    catch (error) { if (detail?.id === id) $("reply-error").textContent = error.message; }
  });
}
async function copy(field, button) {
  try { await navigator.clipboard.writeText(field.value); }
  catch { field.select(); document.execCommand("copy"); }
  const label = button.dataset.label ||= button.textContent;
  button.textContent = "Copied"; setTimeout(() => { button.textContent = label; }, 1500);
}

// ---- wiring ----
const tabs = [...document.querySelectorAll("[role=tab]")];
function showTab(tab) {
  for (const t of tabs) { const on = t === tab; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; $(t.getAttribute("aria-controls")).hidden = !on; }
}
tabs.forEach((tab, i) => {
  tab.addEventListener("click", () => showTab(tab));
  tab.addEventListener("keydown", (e) => {
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault(); const target = tabs[(next + tabs.length) % tabs.length]; showTab(target); target.focus();
  });
});
$("add").addEventListener("click", () => $("files").click());
$("files").addEventListener("change", () => upload([...$("files").files]));
for (const id of ["f-status", "f-provider", "f-sort"]) $(id).addEventListener("change", drawCases);
$("fit").addEventListener("click", () => setZoom(1));
$("zoom-in").addEventListener("click", () => setZoom(zoom + 0.5));
$("zoom-out").addEventListener("click", () => setZoom(zoom - 0.5));
$("covered").addEventListener("change", drawImage);
$("standard").addEventListener("change", () => { if ($("standard").value) $("question").value = $("standard").value; });
$("ask").addEventListener("submit", ask);
$("draft").addEventListener("click", draft);
$("translate").addEventListener("click", translate);
$("copy").addEventListener("click", () => copy($("reply"), $("copy")));
$("copy-urdu").addEventListener("click", () => copy($("urdu"), $("copy-urdu")));
refresh();

const $ = selector => document.querySelector(selector);
const examples = [
  ["Memory", "Laptop 16 GB RAM 1 TB SSD", "Laptop 8 GB RAM 1 TB SSD"],
  ["Screen", "телевизор 43 дюйма", "Телевизор 109,22 см"],
  ["Finish", "weißer Schreibtisch", "Schreibtisch natur mit weißen Metallbeinen"],
  ["Missing specs", "Monitor IPS 27-calowy", "Monitor IPS"],
  ["Color", "camiseta azul", "camiseta azul marino"]
];
const engine = new Worker("worker.js");
let ready = false;
function show(state, text) {
  $("#status").dataset.state = state;
  $("#status").textContent = text;
  $("#rows").replaceChildren();
  $("details").hidden = true;
}
function row(values, state = "") {
  const line = document.createElement("div");
  line.className = "row";
  values.forEach((value,i) => {
    const cell = document.createElement("div");
    cell.textContent = value;
    if (i === 3) cell.dataset.state = state;
    line.append(cell);
  });
  $("#rows").append(line);
}
function submit() {
  if (!ready || !$("form").reportValidity()) return;
  show("", "Checking…");
  engine.postMessage({query: $("#query").value, title: $("#title").value});
}
$("form").onsubmit = event => { event.preventDefault(); submit(); };
$("form").oninput = () => { if (ready) show("", "Compare to update the result"); };
for (const [label, query, title] of examples) {
  const button = document.createElement("button");
  button.textContent = label;
  button.onclick = () => {
    $("#query").value = query;
    $("#title").value = title;
    submit();
  };
  $("#examples").append(button);
}
$("#examples button").click();
engine.onerror = () => show("", "Could not start Python. Reload the page to retry.");
engine.onmessage = ({data}) => {
  if (data.error) return show("", data.error);
  if (data.ready) {
    ready = true;
    $("#go").disabled = false;
    return submit();
  }
  show(data.status, {match:"Match", conflict:"Conflict", unknown:"Insufficient evidence"}[data.status]);
  const sources = specs => specs.map(s => s.source).join(", ") || "—";
  if (data.checks.length) row(["Field", "Query", "Title", "Decision"]);
  for (const c of data.checks) row([c.attribute, sources(c.expected), sources(c.actual), c.status], c.status);
  $("pre").textContent = JSON.stringify(data, null, 2);
  $("details").hidden = false;
};
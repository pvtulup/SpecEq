// Run the same pure Python wheel as the release, in a separate browser thread.
const base = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
async function boot() {
  importScripts(base + "pyodide.js");
  const [py, wheel] = await Promise.all([
    loadPyodide({ indexURL: base }),
    fetch("./speceq.whl")
  ]);
  if (!wheel.ok) throw Error("Wheel unavailable");
  py.unpackArchive(await wheel.arrayBuffer(), "zip", {extractDir: "/home/pyodide"});
  py.runPython("import json, speceq");
  self.onmessage = ({ data }) => {
    try {
      py.globals.set("query", data.query);
      py.globals.set("title", data.title);
      const result = py.runPython("json.dumps(speceq.compare(query, title).to_dict())");
      postMessage(JSON.parse(result));
    } catch {
      postMessage({error: "Could not compare these titles. Try a shorter description."});
    }
  };
  postMessage({ready: true});
}
boot().catch(() => postMessage({error: "Python failed to load. Check your connection and reload."}));

export function createStore(storage, deploymentPath) {
  const path = deploymentPath.replace(/\/index\.html$/, "/");
  const key = (name) => "taxwise-static:v1:" + path + ":" + name;

  function read(name, fallback) {
    try {
      return JSON.parse(storage?.getItem(key(name)) ?? "null") ?? fallback;
    } catch {
      return fallback;
    }
  }

  function write(name, value) {
    if (!storage) throw new Error("Browser storage is unavailable. Allow local storage to save demo data.");
    storage.setItem(key(name), JSON.stringify(value));
  }

  return {
    assessments() {
      const saved = read("assessments", []);
      return Array.isArray(saved) ? saved : [];
    },
    saveAssessment(assessment) {
      write("assessments", [assessment, ...this.assessments()]);
    },
    comparison() {
      const saved = read("comparison", null);
      return Array.isArray(saved?.scenarios) ? saved : null;
    },
    saveComparison(comparison) {
      write("comparison", comparison);
    },
    clear() {
      // Include the retired activity key so older demo data can still be deleted.
      for (const name of ["assessments", "comparison", "activity"]) storage?.removeItem(key(name));
    },
    isDeletedKey(event) {
      return event.newValue === null && (event.key === null ||
        ["assessments", "comparison", "activity"].some((name) => event.key === key(name)));
    },
  };
}

// R105: local test catalog. The engine keeps the chosen request on this
// computer; the web app only sends the scenario name.
export const BENCHMARK_SCENARIOS = Object.freeze({
  "kar": "Kar fotoğrafı",
  "scooter": "Scooter fotoğrafı",
  "ayna-tisortsuz": "Tişörtsüz ayna fotoğrafı",
  "ayna-pembe-sac": "Pembe saçlı ayna fotoğrafı",
  "gece": "Gece fotoğrafı",
  "kafe": "Kafe fotoğrafı",
  "koltuk": "Koltuk fotoğrafı",
  "diger": "Diğer fotoğraf"
});

/** The scenario to send, or null (unknown values are never sent). */
export function benchmarkCase(value) {
  return typeof value === "string" && Object.hasOwn(BENCHMARK_SCENARIOS, value) ? value : null;
}

/** Turkish note for the engine's capture receipt, or "" when nothing was asked. */
export function describeBenchmarkCapture(scenario, receipt) {
  const label = BENCHMARK_SCENARIOS[benchmarkCase(scenario)];
  if (!label) return "";
  if (receipt === "saved") return `${label} test kataloğuna kaydedildi (yalnız bu bilgisayarda). Yerel test laboratuvarı bu işi yeniden oynatabilir.`;
  if (typeof receipt === "string" && receipt.startsWith("refused:catalog-full")) return `${label} kaydedilemedi: test kataloğu 2 GB sınırına ulaştı.`;
  if (typeof receipt === "string" && receipt) return `${label} test kataloğuna kaydedilemedi; iş normal sürüyor.`;
  return `${label} kaydedilemedi: yerel motor test kataloğunu desteklemiyor, motoru güncelle.`;
}

/** Option labels: already captured scenarios are marked so a new capture replaces them knowingly. */
export function benchmarkOptions(captured = []) {
  const have = new Set(Array.isArray(captured) ? captured : []);
  return Object.entries(BENCHMARK_SCENARIOS).map(([value, label]) => ({
    value, label: have.has(value) ? `${label} (kayıtlı, yenisiyle değişir)` : label
  }));
}

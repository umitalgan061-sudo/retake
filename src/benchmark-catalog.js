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
  "paris-gozluk": "Güneş gözlüklü fotoğraf",
  "plaj-sac": "Plaj (saç farkı) fotoğrafı",
  "onden": "Tam önden fotoğraf",
  "profil": "Profil fotoğrafı",
  "sert-gunes": "Sert güneş fotoğrafı",
  "sakalli": "Sakallı fotoğraf",
  "gulumseme": "Gülümseyen fotoğraf",
  "kapali-agiz": "Kapalı ağız fotoğrafı",
  "uzak": "Uzak çekim fotoğrafı",
  "kucuk-yuz": "Küçük yüzlü fotoğraf",
  "yuksek-cozunurluk": "Yüksek çözünürlüklü fotoğraf",
  "kismi-ortulme": "Yüzü kısmen örtülü fotoğraf",
  "karmasik-arka-plan": "Karmaşık arka planlı fotoğraf",
  "diger": "Diğer fotoğraf"
});

/** The scenario to send, or null (unknown values are never sent). */
export function benchmarkCase(value) {
  return typeof value === "string" && Object.hasOwn(BENCHMARK_SCENARIOS, value) ? value : null;
}

/** Turkish note for the engine's capture receipt, or "" when nothing was asked.
 * R115: kind "redraw" is the local FLUX redraw capture. */
export function describeBenchmarkCapture(scenario, receipt, kind = "swap") {
  const base = BENCHMARK_SCENARIOS[benchmarkCase(scenario)];
  if (!base) return "";
  const label = kind === "redraw" ? `${base} (yeniden çizim)` : base;
  if (receipt === "saved") return kind === "redraw"
    ? `${label} test kataloğuna kaydedildi (yalnız bu bilgisayarda). Yerel test laboratuvarı bu FLUX isteğini aynen yeniden oynatabilir.`
    : `${label} test kataloğuna kaydedildi (yalnız bu bilgisayarda). Yerel test laboratuvarı bu işi yeniden oynatabilir.`;
  if (typeof receipt === "string" && receipt.startsWith("refused:catalog-full")) return `${label} kaydedilemedi: test kataloğu 2 GB sınırına ulaştı.`;
  if (typeof receipt === "string" && receipt) return `${label} test kataloğuna kaydedilemedi; iş normal sürüyor.`;
  return `${label} kaydedilemedi: yerel motor test kataloğunu desteklemiyor, motoru güncelle.`;
}

/** Option labels: already captured scenarios are marked so a new capture replaces them knowingly.
 * R115: a scenario may also hold a local FLUX redraw capture (replaced only by a new redraw). */
export function benchmarkOptions(captured = [], redraws = []) {
  const have = new Set(Array.isArray(captured) ? captured : []);
  const drawn = new Set(Array.isArray(redraws) ? redraws : []);
  return Object.entries(BENCHMARK_SCENARIOS).map(([value, label]) => {
    const marks = [have.has(value) ? "değiştirme" : "", drawn.has(value) ? "yeniden çizim" : ""].filter(Boolean);
    if (!marks.length) return { value, label };
    if (marks.length === 1 && marks[0] === "değiştirme") return { value, label: `${label} (kayıtlı, yenisiyle değişir)` };
    return { value, label: `${label} (kayıtlı: ${marks.join(", ")}; aynı türden yenisiyle değişir)` };
  });
}

/** R115: the scenario a local FLUX redraw sends, or null. Cloud providers are never captured. */
export function redrawBenchmarkCase({ provider, redrawSupported, value } = {}) {
  return provider === "local" && redrawSupported === true ? benchmarkCase(value) : null;
}

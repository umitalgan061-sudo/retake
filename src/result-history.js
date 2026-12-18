// R136: keep the last session's looks on this device, only when the person
// turns it on. The photo and the results stay in this browser's IndexedDB;
// nothing is sent to the engine or the cloud. One session is kept (the newest
// replaces the older one) and "Kaydı sil" removes it.

export const HISTORY_PREFERENCE_KEY = "retake-keep-history-v1";
export const MAX_HISTORY_ITEMS = 6;
export const MAX_HISTORY_BYTES = 200 * 1024 * 1024;
const DATABASE_NAME = "retake-private-result-history";
const STORE_NAME = "sessions";
const RECORD_ID = "last";

const isBlob = (value) => Boolean(value) && typeof value.size === "number" && typeof value.type === "string";

/** A storable copy of the history: object URLs are dropped (they die with the page). */
export function historyRecord({ results, shown, target, faceIndex, savedAt }) {
  if (!isBlob(target?.file) || !Array.isArray(results)) return null;
  const items = results.filter((item) => isBlob(item?.blob)).slice(-MAX_HISTORY_ITEMS).map(({ url, ...item }) => item);
  if (items.length === 0) return null;
  const shownIndex = items.findIndex((item) => item.blob === shown?.blob);
  const bytes = target.file.size + items.reduce((sum, item) => sum + item.blob.size, 0);
  return {
    id: RECORD_ID,
    version: 1,
    savedAt: Number.isFinite(savedAt) ? savedAt : Date.now(),
    file: target.file,
    fileName: typeof target.file.name === "string" ? target.file.name : "retake-hedef",
    faceIndex: Number.isInteger(faceIndex) ? faceIndex : null,
    items,
    shownIndex: shownIndex >= 0 ? shownIndex : items.length - 1,
    bytes
  };
}

export function fitsHistoryBudget(record) {
  return Boolean(record) && Number.isFinite(record.bytes) && record.bytes <= MAX_HISTORY_BYTES;
}

/** Only a well-formed record is restored; anything else is ignored, never guessed. */
export function isHistoryRecord(record) {
  return Boolean(record) && record.version === 1 && isBlob(record.file) && Array.isArray(record.items)
    && record.items.length > 0 && record.items.length <= MAX_HISTORY_ITEMS && record.items.every((item) => isBlob(item?.blob))
    && Number.isInteger(record.shownIndex) && record.shownIndex >= 0 && record.shownIndex < record.items.length
    && Number.isFinite(record.savedAt);
}

const pad = (value) => String(value).padStart(2, "0");
const MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

export function describeSavedHistory(record) {
  if (!isHistoryRecord(record)) return "Kayıtlı oturum yok.";
  const date = new Date(record.savedAt);
  const when = `${date.getDate()} ${MONTHS[date.getMonth()]} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  const favourites = record.items.filter((item) => item.favorite).length;
  const megabytes = Math.max(1, Math.round(record.bytes / (1024 * 1024)));
  return `Kayıtlı oturum: ${record.items.length} görünüm${favourites ? ` (${favourites} favori)` : ""}, ${when}, yaklaşık ${megabytes} MB.`;
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    if (!("indexedDB" in globalThis)) {
      reject(new Error("Bu tarayıcı yerel geçmiş saklamayı desteklemiyor."));
      return;
    }
    const request = globalThis.indexedDB.open(DATABASE_NAME, 1);
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE_NAME)) request.result.createObjectStore(STORE_NAME, { keyPath: "id" });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error("Yerel geçmiş açılamadı."));
    request.onblocked = () => reject(new Error("Yerel geçmiş başka bir sekmede kilitli."));
  });
}

async function withStore(mode, action) {
  const database = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(STORE_NAME, mode);
      const request = action(transaction.objectStore(STORE_NAME));
      let result;
      request.onsuccess = () => { result = request.result; };
      request.onerror = () => reject(request.error || new Error("Yerel geçmiş işlemi başarısız."));
      transaction.oncomplete = () => resolve(result);
      transaction.onabort = () => reject(transaction.error || new Error("Yerel geçmiş işlemi iptal edildi."));
    });
  } finally {
    database.close();
  }
}

export async function saveHistory(record) {
  if (!fitsHistoryBudget(record)) throw new Error("Geçmiş yerel saklama sınırını aşıyor.");
  await withStore("readwrite", (store) => store.put(record));
}

export async function loadHistory() {
  const record = await withStore("readonly", (store) => store.get(RECORD_ID));
  return isHistoryRecord(record) ? record : null;
}

export async function clearHistory() {
  await withStore("readwrite", (store) => store.delete(RECORD_ID));
}

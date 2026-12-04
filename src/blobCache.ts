import axios from 'axios';

// Image bytes fetched through axios (see useCoverBlobUrl) are kept as blob:
// URLs for the lifetime of the app, so going back to a page no longer
// downloads every cover again, and at most MAX_CONCURRENT downloads run at
// once so the first covers on screen arrive first instead of all of them
// competing for the NAS at the same time.
export const MAX_CONCURRENT = 6;
export const MAX_ENTRIES = 400;

const cache = new Map<string, Promise<string>>();
const queue: Array<() => void> = [];
let active = 0;

function runNext() {
  while (active < MAX_CONCURRENT && queue.length) {
    active += 1;
    queue.shift()!();
  }
}

function limited<T>(task: () => Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    queue.push(() => {
      task().then(resolve, reject).finally(() => {
        active -= 1;
        runNext();
      });
    });
    runNext();
  });
}

function evictOldest() {
  while (cache.size > MAX_ENTRIES) {
    const [oldestKey, oldest] = cache.entries().next().value as [string, Promise<string>];
    cache.delete(oldestKey);
    oldest.then((url) => URL.revokeObjectURL(url)).catch(() => undefined);
  }
}

export function getBlobUrl(url: string): Promise<string> {
  const hit = cache.get(url);
  if (hit) {
    // Most recently used goes to the end (Map keeps insertion order).
    cache.delete(url);
    cache.set(url, hit);
    return hit;
  }
  const pending = limited(() => axios.get(url, { responseType: 'blob' }))
    .then((res) => URL.createObjectURL(res.data));
  // A failed download is not cached, so the next mount tries again.
  pending.catch(() => {
    if (cache.get(url) === pending) cache.delete(url);
  });
  cache.set(url, pending);
  evictOldest();
  return pending;
}

export function clearBlobCacheForTests() {
  cache.clear();
  queue.length = 0;
  active = 0;
}

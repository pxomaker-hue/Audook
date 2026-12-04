import { useEffect, useState } from 'react';
import { isCapacitorPlatform } from '../native/platform';
import { getApiBase } from '../config';
import { getBlobUrl } from '../blobCache';

// On at least one real device (Xiaomi/MIUI WebView), <img src="http://...">
// to the NAS backend is blocked as mixed content even with
// android.allowMixedContent enabled and even though plain fetch()/XHR to
// the very same host succeeds. Instead of letting the <img> tag do its own
// network fetch (which the WebView polices), fetch the bytes ourselves
// over the already-working fetch path and hand the browser a same-origin
// blob: URL instead - that isn't subject to the mixed-content check at all.
// The blob URLs are shared and kept (see blobCache.ts). `enabled` lets a
// caller wait until the cover is actually on screen before downloading it.
export function useCoverBlobUrl(
  bookId: string,
  coverUrl: string | null | undefined,
  enabled = true
): string | undefined {
  const [blobUrl, setBlobUrl] = useState<string | undefined>(undefined);
  const needsBlob = !!coverUrl && isCapacitorPlatform && coverUrl.startsWith('http://');

  useEffect(() => {
    if (!needsBlob || !coverUrl) {
      setBlobUrl(undefined);
      return;
    }
    if (!enabled) return;

    let cancelled = false;
    const ownOrigin = getApiBase().replace(/\/api\/?$/, '');
    const source = coverUrl.startsWith(ownOrigin)
      ? coverUrl
      : `${getApiBase()}/books/${bookId}/cover-proxy`;

    getBlobUrl(source)
      .then((url) => {
        if (!cancelled) setBlobUrl(url);
      })
      .catch(() => {
        if (!cancelled) setBlobUrl(undefined);
      });

    return () => {
      cancelled = true;
    };
  }, [bookId, coverUrl, needsBlob, enabled]);

  if (!isCapacitorPlatform) return coverUrl ?? undefined;
  return blobUrl;
}

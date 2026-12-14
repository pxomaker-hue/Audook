import React, { useEffect, useRef, useState } from 'react';
import { useCoverBlobUrl } from '../hooks/useCoverBlobUrl';
import { isCapacitorPlatform } from '../native/platform';

interface CoverImageProps {
  bookId: string;
  coverUrl: string | null | undefined;
  alt: string;
  className?: string;
  style?: React.CSSProperties;
  fallback?: React.ReactNode;
}

// Transparent 1x1 GIF: keeps the <img> (and its CSS size) in place while
// the real cover has not been requested yet.
const PLACEHOLDER = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';

// Starts at 300px before the cover scrolls into view, so it is usually
// there by the time it shows.
function useNearViewport(ref: React.RefObject<Element>, active: boolean): boolean {
  const [near, setNear] = useState(!active || typeof IntersectionObserver === 'undefined');
  useEffect(() => {
    if (near || !ref.current) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setNear(true);
          observer.disconnect();
        }
      },
      { rootMargin: '300px' }
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [near, ref]);
  return near;
}

// Drop-in replacement for <img src={cover_url} /> - see useCoverBlobUrl for
// why mobile can't just use the URL directly. Mobile only downloads a cover
// once it is close to the screen; the desktop lets the browser do the same
// with loading="lazy".
const CoverImage: React.FC<CoverImageProps> = ({ bookId, coverUrl, alt, className, style, fallback }) => {
  const imgRef = useRef<HTMLImageElement>(null);
  const near = useNearViewport(imgRef, isCapacitorPlatform && !!coverUrl);
  const src = useCoverBlobUrl(bookId, coverUrl, near);
  // A cover URL that answers with an error or a non-image: show the fallback
  // instead of the browser's broken-image box with the alt text in it.
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  if (!near) {
    return <img ref={imgRef} src={PLACEHOLDER} alt={alt} className={className} style={style} />;
  }
  if (!src || src === failedSrc) return fallback !== undefined ? <>{fallback}</> : null;
  return (
    <img
      src={src}
      alt={alt}
      className={className}
      style={style}
      loading="lazy"
      decoding="async"
      onError={() => setFailedSrc(src)}
    />
  );
};

export default CoverImage;

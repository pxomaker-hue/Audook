import React from 'react';

// Typographic stand-in for a book without a cover: title + author on a colour
// picked from the title, so the same book always looks the same everywhere.
const PALETTE: Array<[string, string]> = [
  ['#2f4858', '#f4efe6'],
  ['#8c3b2e', '#f7ecdf'],
  ['#d9a441', '#1f1a14'],
  ['#3d5a40', '#eef0e4'],
  ['#5b4a7a', '#f1ecf7'],
  ['#e6dccb', '#2a2622'],
  ['#1f2937', '#ffc629'],
  ['#b5574b', '#fff4ea'],
];

export const coverColors = (title: string): [string, string] => {
  let hash = 0;
  for (let i = 0; i < title.length; i++) hash = (hash * 31 + title.charCodeAt(i)) | 0;
  return PALETTE[Math.abs(hash) % PALETTE.length];
};

interface GeneratedCoverProps {
  title: string;
  author?: string | null;
  // Small thumbnails (mini player, history rows): colour + initial only.
  compact?: boolean;
}

const GeneratedCover: React.FC<GeneratedCoverProps> = ({ title, author, compact }) => {
  const [background, color] = coverColors(title || '?');
  return (
    <div
      className={`generated-cover ${compact ? 'compact' : ''}`}
      style={{ background, color }}
      aria-hidden="true"
    >
      {compact ? (
        <span className="generated-cover-initial">{(title || '?').trim().charAt(0).toUpperCase()}</span>
      ) : (
        <>
          <span className="generated-cover-title">{title}</span>
          {author && <span className="generated-cover-author">{author}</span>}
        </>
      )}
    </div>
  );
};

export default GeneratedCover;

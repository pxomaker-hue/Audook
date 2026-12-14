import type { CSSProperties } from 'react';

// Background + initials colour pairs for authors without a photo: the initials
// must stay readable on each background (dark text was invisible on the black one).
const AVATAR_COLORS: CSSProperties[] = [
  { background: '#ffc629', color: '#17161b' },
  { background: '#17161b', color: '#ffc629' },
  { background: '#c3c2c9', color: '#17161b' },
  { background: '#f4f4f2', color: '#17161b' },
];

export const avatarStyle = (index: number): CSSProperties => AVATAR_COLORS[index % AVATAR_COLORS.length];

export const initials = (name: string) =>
  name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map(p => p[0]?.toUpperCase())
    .join('');

// "Zogarth, Astrid Vallet - traducteur" -> "Zogarth": the first credited name,
// for display only (author pages still match the full string).
export const primaryAuthor = (author: string | null | undefined) =>
  (author || '').split(/\s*[,;&]\s*|\s+-\s+/)[0].trim() || (author || '');

// "Primal Hunter · Tome 5 · Zogarth" - reminder line under a chapter title.
export const bookReminder = (book: { title: string; author?: string | null; series_sequence?: string | number | null }) =>
  [
    book.title,
    book.series_sequence != null && book.series_sequence !== '' ? `Tome ${book.series_sequence}` : null,
    primaryAuthor(book.author) || null,
  ].filter(Boolean).join(' · ');

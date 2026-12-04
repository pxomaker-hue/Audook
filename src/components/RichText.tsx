import React, { useMemo } from 'react';
import { sanitizeRichText } from '../richText';

interface RichTextProps {
  text: string | null | undefined;
  className?: string;
  style?: React.CSSProperties;
}

// Shows a description or a bio that may contain HTML (see richText.ts).
const RichText: React.FC<RichTextProps> = ({ text, className, style }) => {
  const html = useMemo(() => sanitizeRichText(text), [text]);
  if (!html) return null;
  return <div className={`rich-text ${className || ''}`.trim()} style={style} dangerouslySetInnerHTML={{ __html: html }} />;
};

export default RichText;

// Book descriptions and author bios come from Audiobookshelf (and online
// lookups) as HTML. They used to be shown as raw text, tags included. These
// helpers keep only harmless formatting tags, with no attributes at all, so
// the result can be rendered as HTML safely. Links are reduced to their
// text: they would otherwise open inside the app window.

const ALLOWED_TAGS = new Set(['P', 'BR', 'B', 'STRONG', 'I', 'EM', 'U', 'UL', 'OL', 'LI', 'BLOCKQUOTE', 'H3', 'H4']);
// Dropped together with everything inside them.
const DROPPED_TAGS = new Set(['SCRIPT', 'STYLE', 'IFRAME', 'OBJECT', 'EMBED', 'TEMPLATE', 'NOSCRIPT', 'SVG', 'MATH', 'HEAD', 'TITLE']);

const TAG_PATTERN = /<\/?[a-z][^>]*>/i;

export function looksLikeHtml(text: string): boolean {
  return TAG_PATTERN.test(text);
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function parse(html: string): HTMLElement {
  const doc = new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html');
  return doc.body;
}

function cleanChildren(source: Node, target: Node, doc: Document) {
  source.childNodes.forEach((node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      target.appendChild(doc.createTextNode(node.textContent || ''));
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const tag = (node as Element).tagName.toUpperCase();
    if (DROPPED_TAGS.has(tag)) return;
    if (ALLOWED_TAGS.has(tag)) {
      // A fresh element: none of the original attributes (on*, style...) survive.
      const copy = doc.createElement(tag.toLowerCase());
      target.appendChild(copy);
      cleanChildren(node, copy, doc);
    } else {
      // Unknown tag (div, span, a, font...): keep its content only.
      cleanChildren(node, target, doc);
    }
  });
}

/** Safe HTML for a description: allowed formatting tags only, plain text escaped with its line breaks kept. */
export function sanitizeRichText(text: string | null | undefined): string {
  if (!text) return '';
  if (!looksLikeHtml(text)) {
    return escapeHtml(text).replace(/\r?\n/g, '<br>');
  }
  const source = parse(text);
  const doc = document.implementation.createHTMLDocument('');
  const container = doc.createElement('div');
  cleanChildren(source, container, doc);
  return container.innerHTML;
}

/** The text alone, for places that show a short excerpt. */
export function richTextToPlain(text: string | null | undefined): string {
  if (!text) return '';
  if (!looksLikeHtml(text)) return text;
  const body = parse(text.replace(/<br\s*\/?>/gi, '\n').replace(/<\/(p|li|h3|h4|blockquote)>/gi, '$&\n'));
  body.querySelectorAll('script, style').forEach((el) => el.remove());
  return (body.textContent || '').replace(/\n{3,}/g, '\n\n').trim();
}

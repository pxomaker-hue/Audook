import { richTextToPlain, sanitizeRichText } from './richText';

describe('sanitizeRichText', () => {
  it('keeps formatting tags and drops their attributes', () => {
    expect(sanitizeRichText('<p class="x" onclick="evil()">Un <b style="c">gras</b></p>'))
      .toBe('<p>Un <b>gras</b></p>');
  });

  it('removes scripts and event handlers entirely', () => {
    const out = sanitizeRichText('<p>ok</p><script>alert(1)</script><img src=x onerror="alert(1)">');
    expect(out).toBe('<p>ok</p>');
  });

  it('keeps only the text of links and unknown tags', () => {
    expect(sanitizeRichText('<div><a href="javascript:x">lien</a> <span>texte</span></div>'))
      .toBe('lien texte');
  });

  it('escapes plain text and keeps its line breaks', () => {
    expect(sanitizeRichText('a < b\nsuite')).toBe('a &lt; b<br>suite');
    expect(sanitizeRichText(null)).toBe('');
  });
});

describe('richTextToPlain', () => {
  it('turns paragraphs and breaks into lines', () => {
    expect(richTextToPlain('<p>Un</p><p>Deux<br>Trois</p>')).toBe('Un\nDeux\nTrois');
  });

  it('leaves plain text alone', () => {
    expect(richTextToPlain('Sans balise')).toBe('Sans balise');
  });
});

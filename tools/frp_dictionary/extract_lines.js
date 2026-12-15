// Dump the text runs of a PDF with their page positions, one JSON object per run.
//
// macOS only: uses the built-in PDFKit through JavaScript for Automation, so no
// PDF library has to be installed.
//
//   osascript -l JavaScript extract_lines.js <file.pdf> [firstPage] [lastPage] > runs.jsonl
//
// A run is consecutive characters (in content-stream order) on one baseline with
// no gap wider than GAP_MAX points. Working from character positions, not
// PDFKit's line selections, matters for tables: PDFKit joins neighbouring cells
// that share a baseline into one "line". Takes about 4 minutes for 150 pages.
//
// Fields: p = page (1-based), x/y = top-left corner in points measured from the
// top-left of the page, w/h = size in points, t = text of the run.
ObjC.import('PDFKit');

var GAP_MAX = 4.0; // a space is ~1.5pt; the narrowest gap between cells is ~10pt
var SAME_LINE = 1.5; // max baseline difference within a run

function run(argv) {
  if (argv.length < 1) {
    throw new Error('usage: extract_lines.js <file.pdf> [firstPage] [lastPage]');
  }
  var doc = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(argv[0]));
  if (doc.isNil()) {
    throw new Error('cannot open PDF: ' + argv[0]);
  }
  var first = parseInt(argv[1] || '1', 10);
  var last = parseInt(argv[2] || String(doc.pageCount), 10);
  var out = [];
  for (var i = first - 1; i < last; i++) {
    var page = doc.pageAtIndex(i);
    var height = page.boundsForBox(0).size.height; // kPDFDisplayBoxMediaBox
    var text = page.string.isNil() ? '' : ObjC.unwrap(page.string);
    var n = page.numberOfCharacters;
    var cur = null;
    var flush = function () {
      if (cur && cur.t.trim()) {
        out.push(JSON.stringify({
          p: i + 1,
          x: +cur.x0.toFixed(1),
          y: +(height - cur.y1).toFixed(1),
          w: +(cur.x1 - cur.x0).toFixed(1),
          h: +(cur.y1 - cur.y0).toFixed(1),
          t: cur.t
        }));
      }
      cur = null;
    };
    for (var k = 0; k < n; k++) {
      var ch = text.charAt(k);
      if (ch === '\n' || ch === '\r') { flush(); continue; }
      // characterBoundsAtIndex disagrees with page.string indices in this PDF;
      // a one-character selection gives the right glyph box.
      var r = page.selectionForRange($.NSMakeRange(k, 1)).boundsForPage(page);
      var x0 = r.origin.x, y0 = r.origin.y, x1 = x0 + r.size.width, y1 = y0 + r.size.height;
      if (r.size.width === 0 && r.size.height === 0) { // no glyph box (e.g. some spaces)
        if (cur) cur.t += ch;
        continue;
      }
      if (ch === ' ' && r.size.width > GAP_MAX) { // PDFKit bridges cells with one wide space
        flush();
        continue;
      }
      if (cur && (Math.abs(y0 - cur.y0) > SAME_LINE || x0 - cur.x1 > GAP_MAX || x0 < cur.x0 - 0.5)) {
        flush();
      }
      if (!cur) {
        if (ch === ' ') continue;
        cur = { x0: x0, y0: y0, x1: x1, y1: y1, t: ch };
      } else {
        cur.t += ch;
        cur.x1 = Math.max(cur.x1, x1);
        cur.y1 = Math.max(cur.y1, y1);
        cur.y0 = Math.min(cur.y0, y0);
      }
    }
    flush();
  }
  return out.join('\n');
}

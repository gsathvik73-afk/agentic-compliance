import * as pdfjsLib from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjsLib.GlobalWorkerOptions.workerSrc = worker;

// Extract text from a PDF (File or URL), reconstructing line breaks by y-position
// so the backend's clause/tag segmentation survives.
export async function extractText(source) {
  const data = source instanceof File ? await source.arrayBuffer() : undefined;
  const doc = await (data
    ? pdfjsLib.getDocument({ data }).promise
    : pdfjsLib.getDocument({ url: source }).promise);

  const pages = [];
  for (let p = 1; p <= doc.numPages; p++) {
    const page = await doc.getPage(p);
    const content = await page.getTextContent();
    let lines = [];
    let lastY = null;
    let line = "";
    for (const item of content.items) {
      const y = Math.round(item.transform[5]);
      if (lastY !== null && Math.abs(y - lastY) > 3) {
        lines.push(line.trim());
        line = "";
      }
      line += item.str;
      lastY = y;
    }
    if (line.trim()) lines.push(line.trim());
    pages.push(lines.join("\n"));
  }
  return pages.join("\n");
}

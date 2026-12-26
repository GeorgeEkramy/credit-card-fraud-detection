/** Reading a PDF statement inside the browser. Loaded only when someone chooses one. */
import { getDocument, GlobalWorkerOptions, PasswordException } from "pdfjs-dist/legacy/build/pdf.mjs";
import PdfWorker from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?worker";
import type { Word } from "./table";

const MAX_PAGES = 60;
GlobalWorkerOptions.workerPort = new PdfWorker();

/** The PDF is locked: a password is needed, or the one given was wrong. */
export const isLocked = (error: unknown) => error instanceof PasswordException;

export async function readPdf(file: File, password?: string): Promise<Word[][]> {
  const loading = getDocument({ data: new Uint8Array(await file.arrayBuffer()), password });
  try {
    const document = await loading.promise;
    const pages: Word[][] = [];
    for (let number = 1; number <= Math.min(document.numPages, MAX_PAGES); number++) {
      const content = await (await document.getPage(number)).getTextContent();
      pages.push(
        content.items.flatMap((item) =>
          "str" in item && item.str.trim()
            ? [{ text: item.str.trim(), x: item.transform[4] as number, y: item.transform[5] as number, width: item.width }]
            : [],
        ),
      );
    }
    return pages;
  } finally {
    await loading.destroy();
  }
}

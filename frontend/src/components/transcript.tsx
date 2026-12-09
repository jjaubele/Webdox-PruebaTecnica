import type { ReactNode } from "react";

type Range = [number, number];

function clean(quote: string): string {
  return quote
    .trim()
    .replace(/^[«"“'….\s]+|[»"”'…\s]+$/g, "")
    .trim();
}

/** Ubica las citas en el texto (exactas o sin distinguir mayúsculas) y une las que se pisan. */
function findRanges(text: string, quotes: string[]): Range[] {
  const lower = text.toLowerCase();
  const ranges: Range[] = [];
  for (const raw of quotes) {
    const q = clean(raw);
    if (q.length < 8) continue;
    let at = text.indexOf(q);
    if (at < 0) at = lower.indexOf(q.toLowerCase());
    if (at >= 0) ranges.push([at, at + q.length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged: Range[] = [];
  for (const r of ranges) {
    const last = merged.at(-1);
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r]);
  }
  return merged;
}

function marked(text: string, offset: number, ranges: Range[]): ReactNode[] {
  const out: ReactNode[] = [];
  let cursor = 0;
  for (const [start, end] of ranges) {
    const s = Math.max(start - offset, 0);
    const e = Math.min(end - offset, text.length);
    if (e <= 0 || s >= text.length) continue;
    if (s > cursor) out.push(text.slice(cursor, s));
    out.push(
      <mark key={`${offset}-${s}`} className="rounded-sm bg-blue-100 px-0.5 text-ink">
        {text.slice(Math.max(s, cursor), e)}
      </mark>,
    );
    cursor = e;
  }
  if (cursor < text.length) out.push(text.slice(cursor));
  return out;
}

const SPEAKER = /^([^:\n]{1,80}):\s?/;

/** Cada línea con la posición donde empieza dentro del texto completo. */
function splitLines(text: string): { line: string; start: number }[] {
  const out: { line: string; start: number }[] = [];
  let start = 0;
  for (const line of text.split("\n")) {
    out.push({ line, start });
    start += line.length + 1;
  }
  return out;
}

/** Transcripción con un hablante por línea y las citas de evidencia resaltadas. */
export function Transcript({ text, quotes = [] }: { text: string; quotes?: string[] }) {
  if (!text.trim()) return <p className="text-sm text-ink-2 italic">Transcripción vacía.</p>;
  const ranges = findRanges(text, quotes);
  const lines = splitLines(text).map(({ line, start: lineStart }, i) => {
    if (!line.trim()) return null;
    const match = SPEAKER.exec(line);
    const speaker = match?.[1];
    const body = match ? line.slice(match[0].length) : line;
    const bodyStart = lineStart + (match ? match[0].length : 0);
    const seller = speaker?.includes("Webdox");
    return (
      <p key={i} className="py-1">
        {speaker && (
          <span className={`font-semibold ${seller ? "text-ink-2" : "text-ink"}`}>{speaker}: </span>
        )}
        {marked(body, bodyStart, ranges)}
      </p>
    );
  });
  return (
    <div className="text-sm leading-relaxed">
      {lines}
      {ranges.length > 0 && (
        <p className="mt-3 text-xs text-ink-2">
          <mark className="rounded-sm bg-blue-100 px-0.5 text-ink">Resaltado</mark>: citas que el modelo
          usó como evidencia.
        </p>
      )}
    </div>
  );
}

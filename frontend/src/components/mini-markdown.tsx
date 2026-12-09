import Link from "next/link";
import type { ReactNode } from "react";

// Markdown mínimo para las respuestas del asistente: párrafos, viñetas, **negrita** y
// enlaces automáticos a reuniones (R027 → explorador). Se arma con elementos de React,
// nunca con HTML crudo: el texto del modelo no puede inyectar marcado.

const INLINE = /(\*\*[^*]+\*\*|\bR\d{3}\b)/g;

function inline(text: string, key: string): ReactNode[] {
  return text.split(INLINE).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={`${key}-${i}`} className="font-semibold">
          {inline(part.slice(2, -2), `${key}-${i}`)}
        </strong>
      );
    }
    if (/^R\d{3}$/.test(part)) {
      return (
        <Link
          key={`${key}-${i}`}
          href={`/reuniones?id=${part}`}
          className="font-mono text-[0.92em] text-series underline decoration-series/30 underline-offset-2 hover:decoration-series"
        >
          {part}
        </Link>
      );
    }
    return part;
  });
}

const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/;

function toBlocks(text: string): ReactNode[] {
  const blocks: ReactNode[] = [];
  let items: string[] = [];
  let ordered = false;

  const flush = () => {
    if (!items.length) return;
    const key = `l${blocks.length}`;
    const children = items.map((item, i) => <li key={i}>{inline(item, `${key}-${i}`)}</li>);
    blocks.push(
      ordered ? (
        <ol key={key} className="list-decimal space-y-1 pl-5">
          {children}
        </ol>
      ) : (
        <ul key={key} className="list-disc space-y-1 pl-5">
          {children}
        </ul>
      ),
    );
    items = [];
  };

  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    if (BULLET.test(line)) {
      const isOrdered = /^\s*\d/.test(line);
      if (items.length && isOrdered !== ordered) flush();
      ordered = isOrdered;
      items.push(line.replace(BULLET, ""));
      continue;
    }
    flush();
    if (!line.trim()) continue;
    // Encabezados de markdown: se muestran como texto destacado, sin el «#».
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    const key = `p${blocks.length}`;
    blocks.push(
      heading ? (
        <p key={key} className="font-semibold">
          {inline(heading[1], key)}
        </p>
      ) : (
        <p key={key}>{inline(line, key)}</p>
      ),
    );
  }
  flush();
  return blocks;
}

export function MiniMarkdown({ text }: { text: string }) {
  return <div className="space-y-2 text-[15px] leading-relaxed">{toBlocks(text)}</div>;
}

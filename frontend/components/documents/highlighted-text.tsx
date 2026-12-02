"use client";

import { useEffect, useRef } from "react";
import type { Entity } from "@/types";

/** Render page text with entity highlights and (optionally) one source passage outlined. */
export function HighlightedText({ text, entities, passage }: { text: string; entities: Entity[]; passage?: { start: number; end: number } | null }) {
  const markRef = useRef<HTMLElement>(null);
  useEffect(() => {
    markRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [passage?.start, passage?.end]);

  const render = (from: number, to: number) => {
    const cuts = new Set<number>([from, to]);
    entities.forEach((e) => {
      if (e.start_position > from && e.start_position < to) cuts.add(e.start_position);
      if (e.end_position > from && e.end_position < to) cuts.add(e.end_position);
    });
    const points = [...cuts].sort((a, b) => a - b);
    const out: React.ReactNode[] = [];
    for (let i = 0; i < points.length - 1; i++) {
      const [s, e] = [points[i], points[i + 1]];
      const ent = entities.find((x) => x.start_position <= s && x.end_position >= e);
      out.push(ent ? (
        <span key={s} className={`ent-${ent.entity_type} rounded-sm px-0.5`}
          title={`${ent.entity_type} · ${ent.extraction_method}${ent.confidence !== null ? ` · ${(ent.confidence * 100).toFixed(0)}%` : " · no model score"}`}>
          {text.slice(s, e)}
        </span>
      ) : <span key={s}>{text.slice(s, e)}</span>);
    }
    return out;
  };

  const p = passage && passage.start >= 0 && passage.end <= text.length && passage.start < passage.end ? passage : null;
  const parts: React.ReactNode = p ? (
    <>
      {render(0, p.start)}
      <mark ref={markRef} className="rounded bg-brand-100/60 px-0.5 outline-2 outline-offset-2 outline-brand-500 [outline-style:solid]">{render(p.start, p.end)}</mark>
      {render(p.end, text.length)}
    </>
  ) : render(0, text.length);
  return <div className="whitespace-pre-wrap font-mono text-[13px] leading-6 text-ink">{parts}</div>;
}

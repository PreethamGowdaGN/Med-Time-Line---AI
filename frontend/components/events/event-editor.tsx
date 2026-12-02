"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/primitives";
import { EVENT_LABELS, EVENT_TYPES } from "@/lib/utils";
import { ApiError, api } from "@/services/api";
import type { EventType, MedicalEvent, Precision } from "@/types";

/** Inline correction form. Saving marks the event as "corrected" and records the reviewer. */
export function EventEditor({ event, onSaved, onCancel }: { event: MedicalEvent; onSaved: (e: MedicalEvent) => void; onCancel: () => void }) {
  const [type, setType] = useState<EventType>(event.event_type);
  const [title, setTitle] = useState(event.title);
  const [description, setDescription] = useState(event.description);
  const [precision, setPrecision] = useState<Precision>(event.date_precision);
  const [date, setDate] = useState(event.event_date ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !description.trim()) { setError("Title and description are required."); return; }
    if (precision !== "unknown" && !date) { setError("Enter a date, or set precision to 'Unknown'."); return; }
    setBusy(true);
    setError(null);
    try {
      const body = precision === "unknown"
        ? { event_type: type, title, description, clear_date: true }
        : { event_type: type, title, description, event_date: date, date_precision: precision };
      onSaved(await api.updateEvent(event.id, body));
      toast.success("Event corrected");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={save} className="grid gap-3 rounded-xl border border-brand-100 bg-brand-50/40 p-4 sm:grid-cols-2" noValidate>
      <div>
        <Label htmlFor={`t-${event.id}`}>Category</Label>
        <Select id={`t-${event.id}`} value={type} onChange={(e) => setType(e.target.value as EventType)}>
          {EVENT_TYPES.map((t) => <option key={t} value={t}>{EVENT_LABELS[t]}</option>)}
        </Select>
      </div>
      <div>
        <Label htmlFor={`ti-${event.id}`}>Title</Label>
        <Input id={`ti-${event.id}`} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={255} />
      </div>
      <div>
        <Label htmlFor={`p-${event.id}`}>Date precision</Label>
        <Select id={`p-${event.id}`} value={precision} onChange={(e) => setPrecision(e.target.value as Precision)}>
          <option value="day">Exact day</option>
          <option value="month">Month only</option>
          <option value="year">Year only</option>
          <option value="unknown">Unknown (no date)</option>
        </Select>
      </div>
      <div>
        <Label htmlFor={`d-${event.id}`}>Date {precision === "month" ? "(any day in the month)" : precision === "year" ? "(any day in the year)" : ""}</Label>
        <Input id={`d-${event.id}`} type="date" value={date} onChange={(e) => setDate(e.target.value)} disabled={precision === "unknown"} />
      </div>
      <div className="sm:col-span-2">
        <Label htmlFor={`de-${event.id}`}>Description</Label>
        <Textarea id={`de-${event.id}`} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={5000} />
      </div>
      {error && <p className="text-sm text-rose-700 sm:col-span-2" role="alert">{error}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" size="sm" loading={busy}>Save correction</Button>
        <Button type="button" size="sm" variant="outline" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

import { redirect } from "next/navigation";

// The document list lives under Event Extraction → Processed documents.
export default function DocumentsIndex() {
  redirect("/events");
}

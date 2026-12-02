import type { Metadata } from "next";
import { Toaster } from "sonner";
import { AuthProvider } from "@/services/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "MedTimeline AI — Medical document timelines",
  description: "Turn medical documents into source-linked, chronological patient timelines with BioBERT.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">
        <AuthProvider>{children}</AuthProvider>
        <Toaster position="top-right" richColors closeButton />
      </body>
    </html>
  );
}

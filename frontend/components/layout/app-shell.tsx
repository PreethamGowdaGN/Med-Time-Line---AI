"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity, FileSearch, GitBranch, LayoutDashboard, LogOut, Menu, Settings, ShieldCheck,
  Upload, Users, FileBarChart, X,
} from "lucide-react";
import { toast } from "sonner";
import { Logo } from "./logo";
import { useAuth } from "@/services/auth";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/primitives";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/patients", label: "Patient Records", icon: Users },
  { href: "/upload", label: "Upload Documents", icon: Upload },
  { href: "/events", label: "Event Extraction", icon: FileSearch },
  { href: "/timeline", label: "Timeline", icon: Activity },
  { href: "/relationships", label: "Relationship Analysis", icon: GitBranch },
  { href: "/reports", label: "Reports", icon: FileBarChart },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [loading, user, router, pathname]);

  useEffect(() => setOpen(false), [pathname]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen">
        <div className="hidden w-64 border-r border-line bg-white p-5 lg:block"><Skeleton className="h-8 w-40" /></div>
        <div className="flex-1 space-y-4 p-8"><Skeleton className="h-8 w-64" /><Skeleton className="h-40 w-full" /></div>
      </div>
    );
  }

  const onLogout = async () => {
    try {
      await logout();
      router.replace("/login");
    } catch {
      toast.error("Could not sign out. Please try again.");
    }
  };

  const nav = (
    <nav className="flex flex-1 flex-col gap-1" aria-label="Main">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || pathname.startsWith(`${href}/`) || (href === "/events" && pathname.startsWith("/documents"));
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
              active ? "bg-brand-50 font-medium text-brand-700" : "text-muted hover:bg-slate-50 hover:text-ink",
            )}
          >
            <Icon className="size-4" aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );

  const userBox = (
    <div className="border-t border-line pt-4">
      <div className="flex items-center gap-3 px-1">
        <div className="flex size-9 items-center justify-center rounded-full bg-brand-100 text-sm font-semibold text-brand-700">
          {user.name.slice(0, 1).toUpperCase()}
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{user.name}</p>
          <p className="flex items-center gap-1 text-xs text-muted">
            {user.role === "admin" && <ShieldCheck className="size-3" aria-hidden />}
            {user.role === "admin" ? "Administrator" : "Healthcare professional"}
          </p>
        </div>
        <button onClick={onLogout} className="rounded-md p-2 text-muted hover:bg-slate-100 hover:text-ink" aria-label="Sign out" title="Sign out">
          <LogOut className="size-4" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="no-print sticky top-0 hidden h-screen w-64 shrink-0 flex-col gap-6 border-r border-line bg-white p-5 lg:flex">
        <Logo href="/dashboard" />
        {nav}
        {userBox}
      </aside>

      {open && (
        <div className="no-print fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/30" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 flex-col gap-6 bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between">
              <Logo href="/dashboard" />
              <button onClick={() => setOpen(false)} aria-label="Close menu" className="p-2"><X className="size-5" /></button>
            </div>
            {nav}
            {userBox}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print flex h-14 items-center gap-3 border-b border-line bg-white px-4 lg:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open menu" className="p-2"><Menu className="size-5" /></button>
          <Logo href="/dashboard" />
        </header>
        <main className="print-full mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">{children}</main>
      </div>
    </div>
  );
}

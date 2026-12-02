"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ApiError } from "@/services/api";

/** Fetch data on mount / when deps change. Returns data, error, loading and a reload function. */
export function useApi<T>(fn: (() => Promise<T>) | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(!!fn);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const load = useCallback(async (silent = false) => {
    if (!fnRef.current) {
      setLoading(false);
      return;
    }
    if (!silent) setLoading(true);
    try {
      setData(await fnRef.current());
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not reach the server");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload: load, setData };
}

/** Read/write the selected patient id in the URL (?patient=ID) so views are linkable. */
export function usePatientParam(): [number | null, (id: number | null) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const raw = params.get("patient");
  const id = raw && /^\d+$/.test(raw) ? Number(raw) : null;
  const set = useCallback(
    (next: number | null) => {
      const p = new URLSearchParams(params.toString());
      if (next === null) p.delete("patient");
      else p.set("patient", String(next));
      router.replace(`${pathname}?${p.toString()}`);
    },
    [params, router, pathname],
  );
  return [id, set];
}

import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";

import { api } from "./api";
import { darken, hexToRgbTriplet } from "./format";
import type { SiteSettings } from "./types";

export function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<SiteSettings>("/api/public/settings/", { auth: false }),
    staleTime: 5 * 60_000,
  });
}

/** Applique les couleurs et le nom de l'académie définis par l'administration. */
export function useBranding() {
  const { data } = useSettings();
  useEffect(() => {
    if (!data) return;
    const root = document.documentElement;
    const rgb = hexToRgbTriplet(data.primary_color);
    const dark = darken(data.primary_color);
    if (rgb) root.style.setProperty("--brand", rgb);
    if (dark) root.style.setProperty("--brand-dark", dark);
    document.title = data.academy_name;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", data.primary_color);
  }, [data]);
}

export function useDocumentTitle(title?: string) {
  const { data } = useSettings();
  useEffect(() => {
    if (!title) return;
    const name = data?.academy_name ?? "Académie";
    document.title = `${title} – ${name}`;
    return () => {
      document.title = name;
    };
  }, [title, data?.academy_name]);
}

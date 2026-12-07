import { useEffect, useState } from "react";

export const themes = ["light", "dark", "system"] as const;
export type Theme = typeof themes[number];
const key = "floodvision.theme";

function initialTheme(): Theme {
  let saved: string | null = null;
  try { saved = localStorage.getItem(key); } catch { /* Storage can be unavailable. */ }
  return themes.find((theme) => theme === saved) ?? "system";
}

export function useTheme() {
  const [theme, updateTheme] = useState<Theme>("system");
  useEffect(() => { updateTheme(initialTheme()); }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  function setTheme(value: Theme) {
    updateTheme(value);
    try { localStorage.setItem(key, value); } catch { /* The in-memory preference still applies. */ }
  }
  return { theme, setTheme };
}

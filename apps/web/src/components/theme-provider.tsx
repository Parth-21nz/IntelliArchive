"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Moon, Sun } from "lucide-react";
import { THEME_STORAGE_KEY } from "@/lib/theme";

type Theme = "light" | "dark";
const ThemeContext = createContext<{
  theme: Theme;
  ready: boolean;
  toggle: () => void;
} | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>("light");
  const [ready, setReady] = useState(false);
  const preference = useRef<Theme | null>(null);

  useEffect(() => {
    const system = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const next = preference.current || (system.matches ? "dark" : "light");
      document.documentElement.dataset.theme = next;
      setTheme(next);
    };
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      preference.current = saved === "light" || saved === "dark" ? saved : null;
    } catch {
      /* Theme switching still works when browser storage is unavailable. */
    }
    apply();
    setReady(true);
    const onSystemChange = () => {
      if (!preference.current) apply();
    };
    const onStorageChange = (event: StorageEvent) => {
      if (event.key !== THEME_STORAGE_KEY && event.key !== null) return;
      preference.current =
        event.newValue === "light" || event.newValue === "dark"
          ? event.newValue
          : null;
      apply();
    };
    system.addEventListener("change", onSystemChange);
    window.addEventListener("storage", onStorageChange);
    return () => {
      system.removeEventListener("change", onSystemChange);
      window.removeEventListener("storage", onStorageChange);
    };
  }, []);

  const toggle = useCallback(() => {
    const next =
      document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    preference.current = next;
    document.documentElement.dataset.theme = next;
    setTheme(next);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      /* Keep the current-tab preference. */
    }
  }, []);

  return (
    <ThemeContext.Provider value={{ theme, ready, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function ThemeToggle() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("ThemeToggle requires ThemeProvider.");
  const { theme, ready, toggle } = context;
  const label = theme === "dark" ? "Use light mode" : "Use dark mode";
  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      onClick={toggle}
      disabled={!ready}
      aria-label={label}
      title={label}
    >
      <Moon className="theme-icon-moon" size={18} />
      <Sun className="theme-icon-sun" size={18} />
    </button>
  );
}

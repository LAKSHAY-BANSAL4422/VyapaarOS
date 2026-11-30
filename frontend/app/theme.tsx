"use client";
import {Sun,Moon} from "lucide-react";

export function ThemeToggle() {
  function toggle() {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    localStorage.theme = theme;
  }
  return <button className="icon-button theme-toggle" aria-label="Switch theme" title="Switch theme" onClick={toggle}>
    <Sun className="sun-icon" size={18}/><Moon className="moon-icon" size={18}/>
  </button>;
}

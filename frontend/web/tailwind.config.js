/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ops: {
          bg: "rgb(var(--ops-bg) / <alpha-value>)",
          panel: "rgb(var(--ops-panel) / <alpha-value>)",
          card: "rgb(var(--ops-card) / <alpha-value>)",
          hover: "rgb(var(--ops-hover) / <alpha-value>)",
          border: "rgb(var(--ops-border) / <alpha-value>)",
          text: "rgb(var(--ops-text) / <alpha-value>)",
          muted: "rgb(var(--ops-muted) / <alpha-value>)",
          subtle: "rgb(var(--ops-subtle) / <alpha-value>)",
          accent: "rgb(var(--ops-accent) / <alpha-value>)",
          accentSoft: "rgb(var(--ops-accent-soft) / <alpha-value>)",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      boxShadow: {
        glass: "0 8px 32px -12px rgba(2, 6, 23, 0.55)",
        glow: "0 0 0 1px rgba(6,182,212,0.32), 0 10px 30px -10px rgba(6,182,212,0.28)",
        crit: "0 0 0 1px rgba(239,68,68,0.5), 0 0 24px -6px rgba(239,68,68,0.45)",
      },
      keyframes: {
        slideIn: {
          "0%": { opacity: "0", transform: "translateX(16px) scale(0.98)" },
          "100%": { opacity: "1", transform: "translateX(0) scale(1)" },
        },
        flowDash: {
          "0%": { strokeDashoffset: "24" },
          "100%": { strokeDashoffset: "0" },
        },
      },
      animation: {
        slideIn: "slideIn 0.22s ease-out both",
        flowDash: "flowDash 1.2s linear infinite",
      },
    },
  },
  plugins: [],
};

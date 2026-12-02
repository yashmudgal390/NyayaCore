/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#ffffff",
        panel: "#f8fafc",
        ink: "#0f172a",
        "ink-muted": "#475569",
        border: "#e2e8f0",
        active: "#1e293b",
      },
    },
  },
  plugins: [],
};


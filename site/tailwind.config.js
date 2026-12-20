/** @type {import('tailwindcss').Config} */
// Palette and fonts copied verbatim from the approved landarch.html design.
export default {
  content: ["./public/index.html"],
  theme: {
    extend: {
      colors: {
        gallery: "#FFFFFF",
        surface: "#FFFFFF",
        canvas: "#F6F6F6",
        hairline: "#EAEAEA",
        ink: "#111111",
        charcoal: "#555555",
        stone: "#555555",
        muted: "#888888",
        trackBase: "#52525B",
        trackSpace: "#0F766E",
        trackCV: "#1D4ED8",
        trackGen: "#B45309",
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        serif: ["var(--font-serif)"],
        mono: ["var(--font-mono)"],
      },
    },
  },
  plugins: [],
};

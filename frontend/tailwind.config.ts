import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#f5efe6",
        ink: "#211b16",
        clay: "#bf6c38",
        pine: "#325048",
        sand: "#efe2cf",
        mist: "#fffaf3",
      },
      boxShadow: {
        panel: "0 18px 60px rgba(57, 33, 16, 0.08)",
      },
      borderRadius: {
        xl2: "1.5rem",
      },
    },
  },
  plugins: [],
};

export default config;


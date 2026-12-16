/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        paytm: "#063b91",
        ink: "#15243a",
      },
      boxShadow: {
        card: "0 10px 30px rgba(20, 47, 91, .08)",
      },
    },
  },
  plugins: [],
};

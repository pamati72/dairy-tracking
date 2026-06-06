/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f0f9f4', 100: '#dcf2e4', 500: '#3a8c5d',
          600: '#2f7349', 700: '#265a3a', 800: '#1f4830',
        }
      }
    }
  },
  plugins: []
}

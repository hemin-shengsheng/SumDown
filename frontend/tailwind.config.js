/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: '#D946EF',
        secondary: '#E879F9',
        cta: '#F97316',
        surface: '#FDF4FF',
        ink: '#86198F',
        inkmuted: '#6B21A8',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        glass: '0 8px 32px rgba(134, 25, 143, 0.12)',
      },
    },
  },
  plugins: [],
}

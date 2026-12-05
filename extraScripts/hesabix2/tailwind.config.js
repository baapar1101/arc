/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './*.php',
    './**/*.php',
  ],
  theme: {
    extend: {
      colors: {
        light: {
          50: '#f0f9ff',
          100: '#e0f2fe',
          200: '#bae6fd',
          300: '#7dd3fc',
        },
        brand: {
          600: '#0284c7',
          500: '#0ea5e9',
          400: '#38bdf8',
          200: '#bae6fd',
        },
        accent: {
          500: '#f97316',
          400: '#fb923c',
          300: '#fdba74',
        },
        success: {
          500: '#059669',
          400: '#10b981',
        },
        violet: {
          500: '#7c3aed',
          400: '#a78bfa',
        },
      },
      fontFamily: {
        sans: ['Yekan Bakh FaNum', 'Tahoma', 'sans-serif'],
      },
      borderRadius: {
        '4xl': '2rem',
      },
    },
  },
  plugins: [],
};

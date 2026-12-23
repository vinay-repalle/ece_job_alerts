import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Relative base: the site lives under /<repo-name>/ on GitHub Pages.
export default defineConfig({ base: './', plugins: [react()] });

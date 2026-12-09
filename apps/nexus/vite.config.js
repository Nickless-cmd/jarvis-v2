import { defineConfig } from 'vite';
export default defineConfig({ base: '/nexus-client/', build: { sourcemap: false },
  server: { proxy: { '/api/auth': 'http://127.0.0.1:8080', '/mcp/': 'http://127.0.0.1:8080', '/nexus/': 'http://127.0.0.1:8080' } } });
